"""How often work comes back: read from words such as "twice a year", and said in words.

A gap that is read too long does harm, such as an alarm that nobody tests. So the shorter gap wins
within one phrase, two phrases that disagree give no answer, and neither does a word with two
meanings, such as "biannual".
"""

import re
from collections.abc import Callable, Sequence

WORDS = "one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve"
COUNTED: list[str] = [*WORDS.split("|")]
_N = rf"(\d{{1,5}}|{WORDS})"
_OR = r"(?: ?(?:to|or|-|\u2013) ?)"
_UNIT = r"(day|week|month|quarter|season|year)"
_LY = r"(daily|weekly|monthly|quarterly|yearly|annually)"
_PER = r"(?:a|per|each|every)"
DAYS = {"day": 1, "week": 7, "month": 30, "quarter": 90, "season": 90, "year": 365}
_LY_UNIT = {"daily": "day", "annually": "year"}
_NAMED = (
    r"(?:spring|summer|fall|autumn|winter|january|february|march|april|may|june|july|august"
    r"|september|october|november|december)"
)
_SEASON = rf"(?:(?:early|mid|late)[- ])?{_NAMED}"
_AND = r"(?:, (?:and )?| and )(?:again )?(?:in )?(?:every |each |the )?"
_START = r"(?<![\w-])(?<!\bbi )"  # not "bi-weekly" or "bi weekly", which is two things
# Two seasons, however the words go on between them. A small "may" is seldom the month.
_TWO_SEASONS = re.compile(
    rf"\b{_NAMED}\b,? (?:and|&|plus) (?:[\w-]+ ){{0,4}}{_NAMED.replace('|may|', '|(?-i:May)|')}\b",
    re.IGNORECASE,
)


def _count(text: str) -> int:
    return int(text) if text.isdigit() else COUNTED.index(text.lower()) + 1


def _each(count: int, unit: str) -> int:
    return count * DAYS[unit.lower()]


def _times(count: int, unit: str) -> int:
    """Twice a year is every 6 months, and not every 182 days."""
    whole = 360 if unit.lower() == "year" and count > 1 else DAYS[unit.lower()]
    return max(1, whole // max(1, count))


def _unit(ly: str) -> str:
    return _LY_UNIT.get(ly.lower(), ly.lower().removesuffix("ly"))


def _every(found: re.Match[str]) -> int:
    """The shorter of "6 to 12 months", or of "2 years or 6 months"."""
    first, unit, other, last = found.groups()
    gaps = [_each(_count(first), unit or last)]
    return min([*gaps, _each(_count(other), last)] if other else gaps)


def _many(found: re.Match[str]) -> int:
    """Three to four times a year: four, because that is the shorter gap."""
    counts = [_count(one) for one in found.groups()[:2] if one]
    return _times(max(counts), found[3])


def _ly_times(found: re.Match[str]) -> int:
    counts = [_count(one) for one in found.groups()[:2] if one]
    return _times(max(counts), _unit(found[3]))


def _seasons(found: re.Match[str]) -> int:
    return _times(len(re.findall(_NAMED, found[0], re.IGNORECASE)), "year")


# How words say how often. Where two of these fit the same words, the first counts.
OFTEN: Sequence[tuple[str, Callable[[re.Match[str]], int]]] = (
    (rf"(?:once )?(?:every|each) (?:other|second) {_UNIT}\b", lambda found: _each(2, found[1])),
    (rf"(?:once )?every {_N}(?: {_UNIT}s?)?{_OR}{_N} {_UNIT}s?\b", _every),
    (rf"(?:once )?every {_N} {_UNIT}s?\b", lambda found: _each(_count(found[1]), found[2])),
    (rf"once {_PER} {_UNIT}\b", lambda found: _each(1, found[1])),
    (rf"once or twice {_PER} {_UNIT}\b", lambda found: _times(2, found[1])),
    (rf"twice {_PER} {_UNIT}\b", lambda found: _times(2, found[1])),
    (rf"(?:{_N}{_OR})?{_N} times {_PER} {_UNIT}\b", _many),
    (rf"(?:twice|semi|half)[- ]?{_LY}\b", lambda found: _times(2, _unit(found[1]))),
    (r"semi[- ]?annual\b", lambda _: 180),
    (rf"(?:{_N}{_OR})?{_N} times (?={_LY}\b)\w+", _ly_times),
    (rf"(?:once )?(?:every|each) {_SEASON}(?:{_AND}{_SEASON})*\b", _seasons),
    (rf"(?:every|each) {_UNIT}\b", lambda found: _each(1, found[1])),
    (r"annual\b", lambda _: 365),
    (rf"{_LY}\b", lambda found: _each(1, _unit(found[1]))),
)


def seasons(text: str) -> str:
    """The season or month that work comes back in, such as "spring and fall". Else empty."""
    found = re.search(rf"\b(?:every|each) ({_SEASON}(?:{_AND}{_SEASON})*)\b", text, re.IGNORECASE)
    return found[1] if found else ""


def gaps(text: str) -> list[tuple[int, int, int]]:
    """Each place that says how often: how many days apart, where it starts and where it ends."""
    said: list[tuple[int, int, int]] = []
    for pattern, days in OFTEN:
        for found in re.finditer(_START + pattern, text, re.IGNORECASE):
            start, end = found.span()
            if all(end <= first or start >= last for _, first, last in said):
                said.append((days(found), start, end))
    return sorted(said, key=lambda one: one[1])


def often(text: str) -> tuple[int, str] | None:
    """How many days apart, and the text without the words that say so. None: it doesn't say, or it
    says two things."""
    said = gaps(text)
    if len({days for days, _, _ in said}) != 1 or said[0][0] < 1:
        return None
    if said[0][0] > _times(2, "year") and _TWO_SEASONS.search(text):
        return None  # "every year in spring and fall" is twice a year
    for _, start, end in reversed(said):
        text = text[:start] + " " + text[end:]
    return said[0][0], text


def in_words(days: int) -> str:
    """The way that `often` reads it back."""
    for unit in ("year", "month", "week", "day"):
        if days % DAYS[unit] == 0:
            many = days // DAYS[unit]
            return f"every {unit}" if many == 1 else f"every {many} {unit}s"
    return f"every {days} days"
