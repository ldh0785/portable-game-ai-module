"""Extractive topic summaries for a single live conversation. No generated facts."""
import math
import re
import unicodedata
from collections import Counter

_STOP = set("""
the this that these those an and but in on of to our we us you your it its is was
were are what where when who how why did can could would should do does me please
tell about said with from there one for again back just have has as be my at seen
그때 아까 방금 우리 그거 있는 내가 내게 어떤 다시 이름 뭐야 무엇 뭐지 뭐더라
그런데 그러면 알려 말해 기억해 기억나 줘 해봐
""".split())
_ENDING = re.compile(r"(?:에서|으로|에는|에도|까지|에게|은|는|이|가|을|를|에|의|와|과|도|로)$")


def keywords(text):
    result = []
    for word in re.findall(r"[^\W_]+", unicodedata.normalize("NFKC", text).casefold()):
        if word in _STOP or word.isdecimal():
            continue
        if len(word) >= 3 and re.fullmatch("[가-힣]+", word):
            root = _ENDING.sub("", word)
            if len(root) >= 2:
                word = root
        if len(word) >= 2 and word not in _STOP and word not in result:
            result.append(word)
    return tuple(result)


def summarize(rows, limit=5):
    """Group related lines by shared terms and retain each thread's latest excerpt."""
    counts = Counter(k for _, _, words in rows for k in words)
    groups = []
    for stamp, text, words in reversed(rows):
        if not words:
            continue
        # Ignore very common terms when linking separate exchanges.
        terms = {w for w in words if counts[w] <= max(2, len(rows) // 3)}
        best = max(groups, key=lambda g: len(g["terms"] & terms), default=None)
        if best and best["terms"] & terms:
            best["count"] += 1
            best["since"] = stamp
            best["shared"].update(best["terms"] & terms)
        else:
            groups.append(dict(time=stamp, since=stamp, count=1, terms=terms,
                               shared=set(), words=words, excerpt=text))
    result = []
    for thread in groups[:limit]:
        tags = sorted(thread["words"], key=lambda w: (w not in thread["shared"], counts[w]))
        result.append(dict(time=thread["time"], since=thread["since"], count=thread["count"],
                           topics=tags[:3], excerpt=thread["excerpt"]))
    return result


def _anchors(question):
    """Emphasize a subject or location over words describing what to retrieve."""
    terms = set()
    for endings in ("에는|에서|에", "은|는|이란|라는|의"):
        for word in re.findall(r"[가-힣]{2,}(?:" + endings + r")(?=\s|[?.!,]|$)", question):
            terms.update(keywords(word))
        if terms:
            break
    for word in re.findall(
            r"\b(?:on|about|inside|under|beside|behind|at|from|that|this)\s+"
            r"(?:(?:the|that|this|my|our|your)\s+)?([a-z][a-z'-]+)", question, re.I):
        terms.update(keywords(word))
    return terms


def select(rows, question):
    """Return a single relevant excerpt. Avoid guessing between tied topics."""
    asked = set(keywords(question))
    if not asked or not rows:
        return ""
    counts = Counter(k for _, _, words in rows for k in words)
    anchors = _anchors(question)
    hits = []
    for pos, (_, text, words) in enumerate(rows):
        overlap = asked.intersection(words)
        if not overlap:
            continue
        score = sum(math.log((len(rows)+1)/counts[w]) for w in sorted(overlap))
        # Prefer a named subject, then the specificity of its strongest match.
        weight = (len(overlap & anchors), -min(counts[w] for w in overlap), score)
        hits.append((weight, pos, text, overlap))
    if not hits:
        return ""
    hits.sort(reverse=True)
    best = hits[0]
    if len(hits) > 1 and best[0] == hits[1][0] and best[3] != hits[1][3]:
        return ""
    if len(hits) > 1 and len(best[3]) == 1 and counts[next(iter(best[3]))] > 2:
        return ""
    return best[2]

