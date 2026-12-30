"""Collect the headlines and write the page to the site/ folder.

Usage: python build.py
"""

import json
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

from news.feeds import collect
from news.group import group
from news.page import render

ROOT = Path(__file__).parent


def main() -> None:
    sources = json.loads((ROOT / "sources.json").read_text(encoding="utf-8"))
    now = datetime.now(timezone.utc)
    articles, failed = collect(sources, now)
    for name, error in failed.items():
        print(f"{name} failed. {error}")
    if len(sources) - len(failed) < len(sources) / 2 or not articles:
        # Stop here, so the last good page stays online.
        sys.exit("Too few feeds worked, so no page was made.")

    groups = group(articles)
    site = ROOT / "site"
    site.mkdir(exist_ok=True)
    (site / "index.html").write_text(render(groups, sources, failed, now), encoding="utf-8")
    for name in ("style.css", "page.js"):
        shutil.copy(ROOT / "news" / name, site / name)
    shared = sum(len({a.source for a in g}) > 1 for g in groups)
    print(f"{len(articles)} headlines, {shared} shared stories. Open site/index.html")


if __name__ == "__main__":
    main()
