# Who covered it?

[![Update page](https://github.com/HValyn/who-covered-it/actions/workflows/update.yml/badge.svg)](https://github.com/HValyn/who-covered-it/actions/workflows/update.yml)

A news page that **groups headlines by story**, so you can see how Pakistani and world outlets report the same event. It updates itself through the day.

**[Open the page](https://hvalyn.github.io/who-covered-it/)**

![Headlines from five outlets about the same story, grouped together](docs/screenshot.png)

No AI model, no API key and no server. It is plain Python with nothing to install.

## How it works

1. **Collect.** Reads the public RSS feeds of 12 outlets and keeps the last 24 hours.
2. **Group.** Compares the words in each headline and in the feed's short description. Rare words count most: "Sheikhupura" says more about a story than "government". This is TF-IDF with average-link clustering, written from scratch in [`news/group.py`](news/group.py).
3. **Publish.** GitHub Actions builds one web page and puts it on GitHub Pages. It is scheduled twice an hour, but GitHub skips many scheduled runs, so updates can be hours apart. The page shows when it was last updated.

If a feed fails, the page names it and carries on. If most feeds fail, the last good page stays online.

## How good is the grouping?

| Test | Result |
|---|---|
| Headlines used to tune it (267, one day) | About 9 in 10 joined pairs were right, and it found about 8 in 10 of the pairs it should |
| Older headlines, not used for tuning (105) | It made 9 shared stories: 7 clearly right, 2 only loosely related |

These are small tests, and an AI assistant judged which matches were right. Known weak spots:
- Long-running stories, such as a war, are often split into several groups.
- Two outlets that describe an event in completely different words are not matched.
- It only works for English headlines.

## Run it

You need Python 3.11 or newer.

```bash
python build.py
```

Then open `site/index.html`. To change the outlets, edit `sources.json`. To run the tests:

```bash
python -m unittest
```

## Respect for publishers

The page shows only headlines, outlet names, times and links to the original articles. It never shows or saves article text or feed descriptions. Headlines belong to their publishers. If you represent an outlet and want it removed, please [open an issue](https://github.com/HValyn/who-covered-it/issues).

The code is under the [MIT licence](LICENSE). The licence does not cover the headlines.
