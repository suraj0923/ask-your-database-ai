"""Rule-based reading of a question. Any word it cannot account for stops the query."""
import re
from datetime import date

from .engine import DIMENSIONS, METRICS, VALUES, make_plan

MONTHS = ["january", "february", "march", "april", "may", "june", "july", "august",
          "september", "october", "november", "december"]
NEGATION = {"not", "except", "excluding", "without", "no", "but", "other", "besides", "non"}
FILLER = {"show", "me", "what", "is", "are", "was", "were", "the", "a", "an", "of", "in", "for",
          "at", "only", "how", "many", "give", "list", "please", "which", "has", "have", "had",
          "there", "our", "did", "do", "does", "patients aged", "aged", "during", "with"}
ALIASES = {"Self-pay": ["self pay", "self-pay", "uninsured"], "80+": ["80+", "over 80"],
           "Orthopedics": ["orthopedics", "orthopaedics", "ortho"],
           "General Medicine": ["general medicine"], "Commercial": ["commercial", "private"]}


class Clarify(ValueError):
    """The question needs rewording. The message says what to change."""


def normalise(question):
    text = question.lower().replace("’", "'")
    text = re.sub(r"[?!,]|\.(?!\d)", " ", text)
    return " " + " ".join(text.split()) + " "


def take(text, pattern):
    """Return every match and the text with those matches removed."""
    found = list(re.finditer(pattern, text))
    return found, re.sub(pattern, " ", text)


def word(phrase):
    return rf"(?<![\w-]){re.escape(phrase)}(?![\w+-])"


def month_after(year, month):
    return date(year + (month == 12), month % 12 + 1, 1)


def periods(text):
    """Find a year comparison or one period. Returns (start, end, compare, rest)."""
    year = r"(202[45])"
    found, rest = take(text, rf"(?:\bcompare )?\b{year} (?:vs|versus|and|with|to|against) {year}\b")
    if found:
        if len(found) > 1 or "compare" not in found[0][0] and not re.search(r"\b(vs|versus)\b", found[0][0]):
            raise Clarify("To compare years, write for example '2024 vs 2025'.")
        pair = sorted(int(y) for y in found[0].groups())
        return None, None, pair, re.sub(r"\bcompare\b", " ", rest)
    spans = []
    found, text = take(text, rf"\bq([1-4]) {year}\b")
    for m in found:
        q, y = int(m[1]), int(m[2])
        spans.append((date(y, 3 * q - 2, 1), month_after(y, 3 * q)))
    found, text = take(text, rf"\b({'|'.join(MONTHS)}) {year}\b")
    for m in found:
        number, y = MONTHS.index(m[1]) + 1, int(m[2])
        spans.append((date(y, number, 1), month_after(y, number)))
    found, text = take(text, rf"\b(?:{year}|(last year))\b")
    for m in found:
        y = int(m[1] or 2025)
        spans.append((date(y, 1, 1), date(y + 1, 1, 1)))
    if len(spans) > 1:
        raise Clarify("Use one period, or compare two years with '2024 vs 2025'.")
    if not spans:
        return None, None, None, text
    return spans[0][0].isoformat(), spans[0][1].isoformat(), None, text


def values(text):
    """Find filter values. 'A or B' and 'A and B' within one dimension mean either."""
    lookup = {}
    for dimension, names in VALUES.items():
        for name in names:
            for alias in ALIASES.get(name, [name.lower()]):
                lookup[alias] = (dimension, name)
    alternatives = "|".join(re.escape(a) for a in sorted(lookup, key=len, reverse=True))
    pattern = rf"(?<![\w-])({alternatives})(?![\w+-])"
    matches = list(re.finditer(pattern, text))
    filters, cut = {}, []
    for i, m in enumerate(matches):
        dimension, name = lookup[m[1]]
        if name not in filters.setdefault(dimension, []):
            filters[dimension].append(name)
        cut.append((m.start(), m.end()))
        if i and lookup[matches[i - 1][1]][0] == dimension:
            gap = text[matches[i - 1].end():m.start()]
            if gap.strip() in ("and", "or"):
                cut.append((matches[i - 1].end(), m.start()))
    for start, end in sorted(cut, reverse=True):
        text = text[:start] + " " + text[end:]
    return {k: sorted(v, key=VALUES[k].index) for k, v in filters.items()}, text


def ranking(text):
    """Find 'top 3', 'bottom 2', 'highest' or 'lowest'."""
    found, text = take(text, r"\b(top|bottom|highest|lowest)(?: (\d+))?\b")
    if len(found) > 1:
        raise Clarify("Ask for either the highest or the lowest, not both.")
    if not found:
        return None, "desc", False, text
    kind, number = found[0].groups()
    return int(number) if number else None, "asc" if kind in ("bottom", "lowest") else "desc", True, text


def parse(question):
    text = normalise(question)
    if set(text.split()) & NEGATION or "n't " in text:
        raise Clarify("Exclusions are not supported. Name the values you want to include.")
    if re.search(r"\b(patients?|people)\b(?! aged)", text):
        raise Clarify("This data counts admissions, not unique patients. Ask about admissions.")
    start, end, compare, text = periods(text)
    top, order, ranked, text = ranking(text)

    found = []
    phrases = sorted(((w, m) for m, spec in METRICS.items() for w in spec["words"]),
                     key=lambda p: len(p[0]), reverse=True)
    for phrase, metric in phrases:
        # "top 3 departments by return rate": here "by" belongs to the measure.
        hits, text = take(text, (r"(?:\bby )?" if ranked else "") + word(phrase))
        found += [metric] * bool(hits)
    if len(set(found)) != 1:
        raise Clarify("Ask about one measure: admissions, returns, return rate or average stay.")

    aliases = {w: d for d, spec in DIMENSIONS.items() for w in spec["words"]}
    names = "|".join(sorted(map(re.escape, aliases), key=len, reverse=True))
    groups = []
    hits, text = take(text, rf"\b(?:by|per|which|across) ({names})(?: (?:and|by) ({names}))?\b")
    for m in hits:
        groups += [aliases[g] for g in m.groups() if g]
    # "top 3 departments" names the grouping without "by".
    if ranked:
        for m in re.finditer(rf"\b({names})\b", text):
            groups.append(aliases[m[1]])
        text = re.sub(rf"\b({names})\b", " ", text)

    filters, text = values(text)
    unknown = [w for w in text.split() if w not in FILLER]
    if unknown:
        raise Clarify("I could not account for: " + ", ".join(sorted(set(unknown))) + ".")
    groups = list(dict.fromkeys(groups))
    if ranked and not groups:
        raise Clarify("Say what to rank, for example 'top 3 departments by return rate'.")
    if ranked and top is None:
        top = 1
    try:
        return make_plan(metric=found[0], group_by=groups, filters=filters, start=start,
                         end=end, top=top, order=order, compare=compare)
    except ValueError as exc:
        raise Clarify(str(exc)) from exc
