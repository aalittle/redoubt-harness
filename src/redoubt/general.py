"""What a model says from its general knowledge, kept apart from what the records say.

A model may tell a person that gutters are cleaned "every spring". It may not tell them what their
own gutters cost, or when they were last cleaned: code reads that from the records. Nothing can
tell the two apart in every case. So this leaves out what looks like the second kind, counts it,
and the page labels the rest as the model's own. See docs/adr/0156.
"""

import re
import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass

from redoubt.ask import one_line

MOST_POINTS = 12
LONGEST_POINT = 600

GENERAL = "General knowledge of the model"
NOT_CHECKED = "It is not from your records, and nothing checked it. It can be wrong."

_NUMBER = (
    r"(\d[\d,.]*|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|\w+teen"
    r"|(twen|thir|for|fif|six|seven|eigh|nine)ty|hundreds?|thousands?|dozens?|several|many)"
)
_MONTH = (
    r"(january|february|march|april|(?-i:May)|june|july|august|september|october|november|december"
    r"|jan|feb|mar|apr|jun|jul|aug|sept?|oct|nov|dec)"
)
_MONEY = re.compile(
    r"[$€£¥]|\b(dollars?|bucks|euros?|cents|usd|cad|eur|gbp)\b"
    rf"|\b{_NUMBER} (pounds|grand)\b",
    re.IGNORECASE,
)
_DATE = re.compile(
    rf"\b{_MONTH}\.? \d|\b\d{{1,2}}(st|nd|rd|th)?( of)? {_MONTH}\b"
    r"|\b\d{4}-\d{1,2}-\d{1,2}\b|\b\d{1,2}/\d{1,2}/\d{2,4}\b",
    re.IGNORECASE,
)
_YEAR = re.compile(r"\b20\d\d\b")  # an older one is history: "paint from before 1978"
_REACH = re.compile(  # a way to reach somebody, which a text in the records can have planted
    r"https?:|www\.|\w\.(?-i:[a-z]{2,}|[A-Z]{2,})\b|\S@\S"
    # Seven digits or more, however they are parted. Two older years are a range, and no phone.
    r"|(?<!\d)(?!1\d{3}\s?[-\u2010-\u2015]\s?1\d{3}(?!\d))\d([\s.()/\u2010-\u2015-]{0,3}\d){6,}",
    re.IGNORECASE,
)
_RECORDS = re.compile(
    r"\b(overdue|days? late|due in|last (done|serviced|paid|spent)|you (have|had|paid|spent|did)"
    r"|you've|your (\w+ ){1,4}(is|are|was|were|has|had)|(your|the) (records?|log|list|history)"
    r"|budget|costs?|pay|paid|spend|price|fee|charges?)\b",
    re.IGNORECASE,
)
_COUNT = re.compile(rf"\b{_NUMBER}\b", re.IGNORECASE)
_MARKS = re.compile(r"^\s*([-*\u2022]|\d{1,2}[.)])\s+")


@dataclass(frozen=True)
class General:
    points: tuple[str, ...]
    left_out: int = 0

    @property
    def missing(self) -> str:
        """What a person has to know about the points that were left out."""
        if not self.left_out:
            return ""
        many, verb = (
            ("1 point", "was") if self.left_out == 1 else (f"{self.left_out} points", "were")
        )
        return (
            f"{many} {verb} left out, for naming an amount, a date, a link or a count that Redoubt"
            " can't check, or for being too long."
        )


def claims(text: str, asked: str = "") -> bool:
    """Whether it holds what only the records can say, or a way to reach somebody. A year or a
    number that the person typed is theirs."""
    text = unicodedata.normalize("NFKC", text)
    if _MONEY.search(text) or _DATE.search(text) or _REACH.search(text):
        return True
    if any(year[0] not in asked for year in _YEAR.finditer(text)):
        return True
    typed = set(re.findall(r"\w+", asked.lower()))
    return any(
        _RECORDS.search(sentence) is not None
        and any(count[0].lower() not in typed for count in _COUNT.finditer(sentence))
        for sentence in re.split(r"(?<=[.!?;])\s+", text)
    )


def general_knowledge(said: Iterable[str], asked: str = "") -> General:
    """The points that a person may see, as plain text. `asked`: the person's own question."""
    points: list[str] = []
    left_out = 0
    for one in said:
        text = _MARKS.sub("", one_line(" ".join(one.split()))).replace("**", "").strip()
        if not text or text in points:
            continue
        if len(points) == MOST_POINTS or len(text) > LONGEST_POINT or claims(text, asked):
            left_out += 1
        else:
            points.append(text)
    return General(tuple(points), left_out)
