import json
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

import build
from news import feeds
from news.feeds import Article, clean, clean_link, collect, read_feed, read_time
from news.group import group
from news.page import PER_SOURCE, render, split_groups

NOW = datetime(2026, 12, 30, 12, 0, tzinfo=timezone.utc)
SOURCE = {"name": "Test", "region": "World", "feed": "https://example.com/feed"}


def rss(*items: str) -> bytes:
    return f"<rss><channel>{''.join(items)}</channel></rss>".encode()


def item(title="A title", link="https://example.com/1", date="Wed, 30 Dec 2026 11:00:00 GMT", more="") -> str:
    return f"<item><title>{title}</title><link>{link}</link><pubDate>{date}</pubDate>{more}</item>"


def article(title: str, source="A", hint="", hours=1, region="World") -> Article:
    link = f"https://example.com/{abs(hash((title, source)))}"
    return Article(title, link, source, region, NOW - timedelta(hours=hours), hint)


class ReadingFeeds(unittest.TestCase):
    def test_every_date_style_seen_in_real_feeds(self):
        for text in (
            "Wed, 30 Dec 2026 08:00:00 GMT", "Wed, 30 Dec 2026 03:00:00 -0500", "Wed, 30 Dec 26 13:00:00 +0500",
            "Wed, 30 Dec 2026 13:00:00 +05:00", "2026-12-30T13:00:00+05:00", "2026-12-30T08:00:00Z",
        ):
            self.assertEqual(read_time(text), datetime(2026, 12, 30, 8, tzinfo=timezone.utc), text)
        self.assertIsNone(read_time("yesterday"))

    def test_old_undated_repeated_and_future_items(self):
        found = read_feed(rss(
            item("Old", "https://example.com/old", "Fri, 21 Nov 2025 06:33:00 +0500"), item("No date", "https://example.com/n", "soon"),
            item("Good"), item("Good again"), item("Future", "https://example.com/f", "Thu, 31 Dec 2026 23:00:00 GMT"),
        ), SOURCE, NOW)
        self.assertEqual([a.title for a in found], ["Good", "Future"])
        self.assertEqual(found[1].time, NOW)

    def test_atom_feeds_work(self):
        data = b"""<feed xmlns="http://www.w3.org/2005/Atom"><entry><title>Hi</title><link rel="self" href="https://example.com/x"/>
        <link href="https://example.com/real"/><updated>2026-12-30T10:00:00Z</updated></entry></feed>"""
        self.assertEqual(read_feed(data, SOURCE, NOW)[0].link, "https://example.com/real")

    def test_text_and_links_are_cleaned(self):
        self.assertEqual(clean(" <b>Rs5</b> &amp;amp; more\n"), "Rs5 & more")
        self.assertEqual(clean_link("https://e.com/a?id=5&utm_source=x&at_medium=RSS#top"), "https://e.com/a?id=5")
        for bad in ("javascript:alert(1)", "data:text/html,x", "/relative", "https://", "http://[bad"):
            self.assertIsNone(clean_link(bad), bad)

    def test_entity_bombs_are_refused(self):
        with self.assertRaises(ValueError):
            read_feed(b'<!DOCTYPE x [<!ENTITY a "aaaa">]><rss/>', SOURCE, NOW)

    def test_one_broken_feed_does_not_stop_the_rest(self):
        sources = [SOURCE, {**SOURCE, "name": "Down", "feed": "https://example.com/down"}, {**SOURCE, "name": "Html", "feed": "https://example.com/html"}]

        def fake(url):
            if url.endswith("down"):
                raise OSError("no answer")
            return b"<!doctype html><p>Blocked" if url.endswith("html") else rss(item())

        with mock.patch.object(feeds, "download", fake):
            articles, failed = collect(sources, NOW)
        self.assertEqual(len(articles), 1)
        self.assertEqual(set(failed), {"Down", "Html"})


class Grouping(unittest.TestCase):
    FILLER = [
        "Gold price drops in Karachi market", "Mongolia enthrones new Buddhist leader", "Tennis talent primed for 2027 season",
        "Heavy snowfall cripples Gilgit roads", "Astronauts complete third spacewalk", "Petrol price raised for January",
    ]

    def together(self, one, two):
        articles = [article(t, source=f"S{i}") for i, t in enumerate([one, two, *self.FILLER])]
        return any({one, two} <= {a.title for a in g} for g in group(articles))

    def test_same_event_in_different_words(self):
        self.assertTrue(self.together("Philomena Lee, whose search for her son inspired film, dies aged 93", "Adoption rights campaigner Philomena Lee dies"))
        self.assertTrue(self.together("Five killed as roof collapses at Sheikhupura workshop", "At least 5 killed in roof collapse in Sheikhupura"))

    def test_different_events_stay_apart(self):
        self.assertFalse(self.together("Avalanche kills four soldiers", "Four dead after storms in Texas"))
        self.assertFalse(self.together("Pakistan signs trade agreement", "Pakistan wins hockey final"))

    def test_nothing_is_lost_or_repeated(self):
        articles = [article(t, source=s) for t in self.FILLER for s in "ABC"]
        self.assertEqual(sorted(id(a) for g in group(articles) for a in g), sorted(id(a) for a in articles))
        self.assertEqual(len(group(articles)), len(self.FILLER))
        self.assertEqual(group([]), [])


class Page(unittest.TestCase):
    def test_headlines_cannot_add_code_to_the_page(self):
        bad = article('<script>alert(1)</script> "quoted" %%UPDATED%%')
        bad.link = 'https://example.com/"onclick="x'
        html = render([[bad]], [SOURCE], {}, NOW)
        self.assertNotIn("<script>alert", html)
        self.assertNotIn('"onclick="', html)
        self.assertIn("%%UPDATED%%", html)

    def test_feed_descriptions_are_never_published(self):
        html = render([[article("Title", hint="Private words"), article("Title", "B", hint="Private words")]], [SOURCE], {}, NOW)
        self.assertNotIn("Private words", html)

    def test_order_and_limit_per_outlet(self):
        big = [article("x", s) for s in "ABC"]
        small = [article("y", s) for s in "AB"]
        singles = [[article(f"story {i}", "Busy", hours=i)] for i in range(PER_SOURCE + 5)]
        shared, latest = split_groups([small, *singles, big])
        self.assertEqual([len(g) for g in shared], [3, 2])
        self.assertEqual([a.title for a in latest], [f"story {i}" for i in range(PER_SOURCE)])

    def test_same_outlet_twice_is_not_a_shared_story(self):
        shared, latest = split_groups([[article("x", "A"), article("z", "A")]])
        self.assertEqual((len(shared), len(latest)), (0, 2))

    def test_failed_outlets_are_named(self):
        self.assertIn("Not available this time: Down &amp; Co.", render([], [SOURCE, SOURCE], {"Down & Co": "x"}, NOW))

    def test_no_page_is_made_when_most_feeds_fail(self):
        sources = json.loads((Path(build.__file__).parent / "sources.json").read_text())
        failed = {s["name"]: "down" for s in sources[:-1]}
        with mock.patch.object(build, "collect", return_value=([article("x")], failed)), mock.patch("builtins.print"):
            with self.assertRaises(SystemExit):
                build.main()


if __name__ == "__main__":
    unittest.main()
