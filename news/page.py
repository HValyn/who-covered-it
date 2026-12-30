"""Turn grouped headlines into one web page."""

from datetime import datetime
from html import escape
from pathlib import Path

from news.feeds import Article

HERE = Path(__file__).parent
PER_SOURCE = 8  # Stops one busy outlet from filling the page


def _time(moment: datetime) -> str:
    return f'<time datetime="{moment:%Y-%m-%dT%H:%M:%SZ}">{moment:%d %b, %H:%M} UTC</time>'


def _link(article: Article) -> str:
    return f'<a href="{escape(article.link, quote=True)}" rel="noopener noreferrer">{escape(article.title)}</a>'


def _story(group: list[Article]) -> str:
    outlets = len({a.source for a in group})
    regions = " ".join(sorted({a.region for a in group}))
    rows = "".join(
        f'<li><span class="source">{escape(a.source)}</span> {_link(a)} {_time(a.time)}</li>' for a in group[1:]
    )
    lead = group[0]
    return (
        f'<article class="item story" data-region="{escape(regions)}"><p class="count">{outlets} outlets</p>'
        f'<h3>{_link(lead)}</h3><p class="meta"><span class="source">{escape(lead.source)}</span> {_time(lead.time)}</p>'
        f"<ul>{rows}</ul></article>"
    )


def _single(article: Article) -> str:
    return (
        f'<li class="item" data-region="{escape(article.region)}">{_link(article)}'
        f'<p class="meta"><span class="source">{escape(article.source)}</span> {_time(article.time)}</p></li>'
    )


def split_groups(groups: list[list[Article]]) -> tuple[list[list[Article]], list[Article]]:
    """Stories from two or more outlets, most covered first, then everything else by time."""
    shared = [g for g in groups if len({a.source for a in g}) > 1]
    shared.sort(key=lambda g: (len({a.source for a in g}), max(a.time for a in g)), reverse=True)
    rest = sorted((a for g in groups if len({a.source for a in g}) == 1 for a in g), key=lambda a: a.time, reverse=True)
    used: dict[str, int] = {}
    latest = []
    for article in rest:
        used[article.source] = used.get(article.source, 0) + 1
        if used[article.source] <= PER_SOURCE:
            latest.append(article)
    return shared, latest


def render(groups: list[list[Article]], sources: list[dict], failed: dict[str, str], now: datetime) -> str:
    shared, latest = split_groups(groups)
    note = f" Not available this time: {escape(', '.join(sorted(failed)))}." if failed else ""
    values = {
        "UPDATED": _time(now),
        "TOTAL": str(sum(len(g) for g in groups)),
        "OUTLETS": str(len(sources) - len(failed)),
        "NOTE": note,
        "SHARED": "\n".join(_story(g) for g in shared) or "<p>No shared stories right now.</p>",
        "LATEST": "\n".join(_single(a) for a in latest),
    }
    # One pass over the template, so a headline can never be mistaken for a placeholder.
    pieces = (HERE / "template.html").read_text(encoding="utf-8").split("%%")
    return "".join(values[piece] if i % 2 else piece for i, piece in enumerate(pieces))
