"""Download news feeds and read them safely."""

import html
import re
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
from xml.etree import ElementTree

AGENT = "news-headlines-page/1.0 (reads public RSS feeds at most twice an hour)"
MAX_BYTES = 5_000_000


@dataclass
class Article:
    title: str
    link: str
    source: str
    region: str
    time: datetime
    # The feed's own short description. Used only to match stories, never shown or saved.
    hint: str = field(default="", repr=False)


def clean(text: str | None) -> str:
    """Turn feed text, which may hold HTML, into one plain line."""
    text = html.unescape(re.sub(r"<[^>]*>", " ", html.unescape(text or "")))
    text = "".join(c for c in text if c.isprintable() or c.isspace())
    return " ".join(text.split())


def clean_link(link: str) -> str | None:
    """Accept web links only, and drop tracking details."""
    try:
        parts = urlsplit(link.strip())
    except ValueError:
        return None
    if parts.scheme not in ("http", "https") or not parts.hostname:
        return None
    tracking = ("utm_", "at_", "maca", "traffic_source")
    query = urlencode([(k, v) for k, v in parse_qsl(parts.query) if not k.startswith(tracking)])
    return urlunsplit((parts.scheme, parts.netloc, parts.path, query, ""))


def read_time(text: str) -> datetime | None:
    """Read the date styles that news feeds really use."""
    text = re.sub(r"([+-]\d\d):(\d\d)$", r"\1\2", text.strip())
    # Some feeds write "30 Dec 26" for 2026.
    text = re.sub(r"(\d{1,2} [A-Z][a-z]{2}) (\d\d) (?=\d\d:)", r"\1 20\2 ", text)
    for reader in (parsedate_to_datetime, datetime.fromisoformat):
        try:
            time = reader(text)
        except (ValueError, TypeError, IndexError):
            continue
        return (time if time.tzinfo else time.replace(tzinfo=timezone.utc)).astimezone(timezone.utc)
    return None


def _name(tag: object) -> str:
    return tag.rsplit("}", 1)[-1] if isinstance(tag, str) else ""


def read_feed(data: bytes, source: dict, now: datetime, hours: int = 24) -> list[Article]:
    """Return the recent articles in one RSS or Atom feed."""
    # Entity definitions can be used to make a small file expand without limit.
    if b"<!ENTITY" in data.upper():
        raise ValueError("feed defines entities")
    articles, seen = [], set()
    for item in ElementTree.fromstring(data.strip()).iter():
        if _name(item.tag) not in ("item", "entry"):
            continue
        parts: dict[str, str] = {}
        for child in item:
            value = child.text or ""
            if _name(child.tag) == "link" and child.get("href") and child.get("rel", "alternate") == "alternate":
                value = child.get("href", "")
            if value.strip():
                parts.setdefault(_name(child.tag), value)
        title = clean(parts.get("title"))
        link = clean_link(parts.get("link", ""))
        time = read_time(parts.get("pubDate") or parts.get("date") or parts.get("published") or parts.get("updated") or "")
        if not title or not link or not time or link in seen:
            continue
        time = min(time, now)  # A wrong clock must not pin a story to the top.
        if now - time > timedelta(hours=hours):
            continue
        seen.add(link)
        hint = clean(parts.get("description") or parts.get("summary"))[:300]
        articles.append(Article(title[:300], link, source["name"], source["region"], time, hint))
    return articles


def download(url: str) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": AGENT, "Accept": "application/rss+xml, application/xml, text/xml, */*"})
    with urllib.request.urlopen(request, timeout=25) as response:
        data = response.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise ValueError("feed is too large")
    return data


def collect(sources: list[dict], now: datetime) -> tuple[list[Article], dict[str, str]]:
    """Read every feed. One broken feed never stops the others."""

    def one(source: dict) -> tuple[list[Article], str]:
        error = ""
        for _ in range(2):
            try:
                return read_feed(download(source["feed"]), source, now), ""
            except Exception as exc:  # Any failure only affects this source.
                error = f"{type(exc).__name__}: {exc}"
        return [], error

    with ThreadPoolExecutor(8) as pool:
        results = list(pool.map(one, sources))
    articles = [article for found, _ in results for article in found]
    return articles, {s["name"]: error for s, (_, error) in zip(sources, results) if error}
