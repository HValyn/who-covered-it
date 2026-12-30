"""Group headlines about the same event, using word counts only.

Rare words matter most: "Hafizabad" says more about a story than "government".
Two groups are joined while their articles are similar enough on average.
"""

import math
import re
from collections import Counter

from news.feeds import Article

THRESHOLD = 0.21
TITLE_WEIGHT = 2.0

COMMON = set(
    "a about after again against all also am amid an and any are as at back be been before being between both but by can could "
    "day days did do does down during each for from further get gets go goes had has have he her here hers him his how i if in "
    "into is it its just latest live look made make makes many may me more most must my new news no nor not now of off on once "
    "one only or other our out over own per put says said say saying see sees set she should since so some still such take takes "
    "than that the their them then there these they this those three through to today told too two under until up update updates "
    "us use very was watch way we week weeks were what when where which while who why will with without would year years you your "
    "first last people report reports reported according four five six time".split()
)
SHORT = {"u.s.": "usa", "u.s": "usa", "us": "usa", "u.n.": "un", "u.k.": "uk", "american": "usa", "america": "usa", "pm": "premier"}


def words(text: str) -> list[str]:
    # "US" the country would be lost next to "us" the word, so check it before lowering.
    text = re.sub(r"\bUS\b", "usa", text).lower().replace("’", "'")
    found = []
    for word in re.findall(r"[^\W_][\w.'-]*", text):
        word = SHORT.get(word, word) if word != "us" else "us"
        word = re.sub(r"'s?$", "", word.strip(".-'"))
        if word in COMMON or (len(word) < 3 and word not in ("un", "uk", "eu")):
            continue
        found.append(stem(word))
    return found


def stem(word: str) -> str:
    """Cut common endings so that "strikes" and "striking" match "strike"."""
    if len(word) > 4 and word.isalpha():
        for ending, new in (("ies", "y"), ("ing", ""), ("ed", ""), ("es", ""), ("s", "")):
            if word.endswith(ending) and len(word) - len(ending) >= 3 and not word.endswith("ss"):
                word = word[: -len(ending)] + new
                break
        if len(word) > 4 and word.endswith("e"):
            word = word[:-1]
    return word


def vectors(articles: list[Article]) -> list[dict[str, float]]:
    counts = []
    for article in articles:
        count: Counter = Counter()
        for word in set(words(article.title)):
            count[word] += TITLE_WEIGHT
        for word in set(words(article.hint)):
            count[word] += 1
        counts.append(count)
    used_in = Counter(word for count in counts for word in count)
    result = []
    for count in counts:
        vector = {w: n * math.log((len(articles) + 1) / used_in[w]) for w, n in count.items()}
        length = math.sqrt(sum(v * v for v in vector.values())) or 1
        result.append({w: v / length for w, v in vector.items()})
    return result


def likeness(a: dict[str, float], b: dict[str, float]) -> float:
    if len(a) > len(b):
        a, b = b, a
    return sum(value * b[word] for word, value in a.items() if word in b)


def group(articles: list[Article], threshold: float = THRESHOLD) -> list[list[Article]]:
    """Join the closest pair of groups again and again, by average likeness."""
    vecs = vectors(articles)
    members = {i: [i] for i in range(len(articles))}
    like: dict[int, dict[int, float]] = {i: {} for i in members}
    for i in members:
        for j in range(i):
            score = likeness(vecs[i], vecs[j])
            if score > 0.02:
                like[i][j] = like[j][i] = score
    while True:
        best = max(((s, i, j) for i in like for j, s in like[i].items() if j < i), default=(0, 0, 0))
        if best[0] < threshold:
            break
        _, keep, gone = best
        a, b = len(members[keep]), len(members[gone])
        for other in (like[keep].keys() | like[gone].keys()) - {keep, gone}:
            score = (a * like[keep].get(other, 0) + b * like[gone].get(other, 0)) / (a + b)
            like[keep][other] = like[other][keep] = score
            like[other].pop(gone, None)
        like[keep].pop(gone, None)
        del like[gone]
        members[keep] += members.pop(gone)

    def in_order(group_members: list[int]) -> list[Article]:
        """Newest first, but start with the headline closest to all the others."""
        lead = max(group_members, key=lambda i: sum(likeness(vecs[i], vecs[j]) for j in group_members))
        rest = sorted((i for i in group_members if i != lead), key=lambda i: articles[i].time, reverse=True)
        return [articles[i] for i in [lead, *rest]]

    return [in_order(m) for m in members.values()]
