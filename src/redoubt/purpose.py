"""What an app answers, and what it won't: said once, and used everywhere.

The Ask page groups its examples by it, "What can you do?" is answered from it, and a question
that meets a limit is refused with the reason. The harness doesn't start with a promise that
nothing keeps (`check`), and `unkept` tries every example for an app's tests.

It is no security control. It gives no agent any access and takes none away: tools, the read role
and approvals do that. See docs/adr/0157-an-app-says-what-it-answers.md.
"""

import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, ClassVar

from redoubt.injection import strip_controls
from redoubt.tools import ToolError

if TYPE_CHECKING:  # agents.py imports this module
    from redoubt.agents import PackSpec


@dataclass(frozen=True)
class LookUp:
    """The records, read by rules."""

    by: str  # the agent, which has a reader
    examples: Sequence[str]
    title: ClassVar[str] = "Look something up"
    rests_on: ClassVar[str] = "Straight from your records."
    without: ClassVar[str] = ""  # what is missing while no model is on
    terminal: ClassVar[bool] = True


@dataclass(frozen=True)
class Judge:
    """The records, weighed by a model."""

    by: str  # the agent
    examples: Sequence[str]
    gets: str = ""  # which questions, for the model that sorts them. Empty: what the agent is
    title: ClassVar[str] = "Weigh what matters"
    rests_on: ClassVar[str] = "From your records, weighed by a model. Code works out the figures."
    without: ClassVar[str] = "No model is on now, so nothing weighs them."
    terminal: ClassVar[bool] = False


@dataclass(frozen=True)
class Advise:
    """What the model knows in general, labeled as that."""

    by: str  # the agent
    examples: Sequence[str]
    gets: str = ""  # which questions, for the model that sorts them. Empty: what the agent is
    title: ClassVar[str] = "Get general advice"
    rests_on: ClassVar[str] = "From what the model knows in general. Nothing checks it."
    without: ClassVar[str] = "No model is on now, so there is no advice."
    terminal: ClassVar[bool] = False


@dataclass(frozen=True)
class Act:
    """A change, which waits until a person approves it."""

    by: str  # the kind of proposal
    examples: Sequence[str]
    title: ClassVar[str] = "Have a change prepared"
    rests_on: ClassVar[str] = "It waits in Review, and nothing is saved until you approve it."
    without: ClassVar[str] = ""
    terminal: ClassVar[bool] = False


Kind = LookUp | Judge | Advise | Act


@dataclass(frozen=True)
class Limit:
    """A question that people are likely to ask, and that the app has no answer to."""

    question: str
    why: str
    instead: str  # a question that it does answer
    also: Sequence[str] = ()  # other ways to ask the same


_ABOUT_ITSELF = (
    "What can you do?",
    "What can this do?",
    "What can this app do?",
    "What can Redoubt do?",
    "What do you do?",
    "What can I ask?",
    "What can I ask you?",
    "What should I ask?",
    "What questions can I ask?",
    "What questions can you answer?",
    "What can you answer?",
    "What can you help with?",
    "What can you help me with?",
    "What can you tell me?",
    "How can you help?",
    "How can you help me?",
    "Help",
)
# Words that change nothing about which question it is. Kept few, because a question that is refused
# by mistake is worse than one that an agent has to decline.
_PASSED_OVER = {
    "a",
    "an",
    "the",
    "my",
    "our",
    "your",
    "please",
    "hi",
    "hello",
    "hey",
    "now",
    "here",
}
_NAME = re.compile(r"\{(\w*)\}")


def _plain(text: str) -> tuple[str, ...]:
    text = text.lower().replace("\u2019", "'").replace("what's", "what is")
    words = re.findall(r"[\w']+", text)
    return tuple(word for word in words if word not in _PASSED_OVER) or tuple(words)


_ITSELF = frozenset(_plain(one) for one in _ABOUT_ITSELF)


@dataclass(frozen=True)
class Purpose:
    description: str  # one sentence
    answers: Sequence[Kind]
    limits: Sequence[Limit] = ()
    # What `{item}` in an example stands for: a name from the person's own records, read when the
    # page asks. An example with a name that isn't there is left out.
    names: Callable[[], Mapping[str, str]] = dict[str, str]
    # How words begin that can mean trouble now, such as "leak". A model may take a question for one
    # of the limits, and it can be wrong. It never may with such a word in it.
    urgent: Sequence[str] = ()

    def asks_what_it_does(self, text: str) -> bool:
        return _plain(text) in _ITSELF

    def sounds_urgent(self, text: str) -> bool:
        return any(
            word.startswith(one.lower())
            for word in re.findall(r"\w+", text.lower())
            for one in self.urgent
        )

    def limit_on(self, text: str) -> Limit | None:
        """The limit that a question meets: its own question, or another way to ask it. Code
        compares the words, so one that is asked in a new way is not caught."""
        asked = _plain(text)
        return next(
            (
                limit
                for limit in self.limits
                if asked and asked in {_plain(one) for one in (limit.question, *limit.also)}
            ),
            None,
        )

    def examples(self, owner: bool = True) -> list[tuple[Kind, list[str]]]:
        """Each kind once, with its examples as a person can ask them. Two agents or two changes of
        one kind are one group: a person doesn't need to know who answers. Only an owner may
        propose a change, so nobody else is offered one."""
        grouped: dict[type[Kind], tuple[Kind, list[str]]] = {}
        for kind, examples in self.filled():
            if isinstance(kind, Act) and not owner:
                continue
            grouped.setdefault(type(kind), (kind, []))[1].extend(examples)
        return list(grouped.values())

    def filled(self) -> list[tuple[Kind, list[str]]]:
        """What each entry of `answers` gives, for `unkept`."""
        names: Mapping[str, str] = {}
        if any(_NAME.search(one) for kind in self.answers for one in kind.examples):
            try:
                names = self.names()
            except ToolError:  # the records can't be read. The other examples still hold
                names = {}
        filled: list[tuple[Kind, list[str]]] = []
        for kind in self.answers:
            here = [
                _NAME.sub(lambda name: strip_controls(names[name[1]]), one)
                for one in kind.examples
                if all(names.get(name) for name in _NAME.findall(one))
            ]
            if here:
                filled.append((kind, here))
        return filled

    def as_data(self, owner: bool) -> dict[str, Any]:
        """For the page."""
        return {
            "description": self.description,
            "answers": [
                {
                    "title": kind.title,
                    "rests_on": kind.rests_on,
                    "without": kind.without,
                    "examples": examples,
                }
                for kind, examples in self.examples(owner)
            ],
            "limits": [
                {"question": one.question, "why": one.why, "instead": one.instead}
                for one in self.limits
            ],
        }


def check(purpose: Purpose, pack: "PackSpec") -> str | None:
    """What is wrong with it, or None. It reads the declaration only, and no records."""
    agents = {agent.name: agent for agent in pack.agents}
    proposals = {kind.name for kind in pack.proposal_kinds}
    looks = pack.surface is not None and pack.surface.inquirer is not None
    if not purpose.answers:
        return "it answers nothing"
    for kind in purpose.answers:
        what = f"{type(kind).__name__} by {kind.by!r}"
        if not kind.examples:
            return f"{what} has no example"
        if isinstance(kind, Act):
            if kind.by not in proposals:
                return f"{what}, but the pack has no such kind of proposal"
        elif (agent := agents.get(kind.by)) is None:
            return f"{what}, but the pack has no such agent"
        elif isinstance(kind, LookUp) and agent.reader is None:
            return f"{what}, but that agent has no reader"
        elif isinstance(kind, LookUp) and agent != pack.agents[0]:
            return f"{what}, but questions go to the reader of the pack's first agent"
        elif not isinstance(kind, LookUp) and not looks:
            return f"{what}, but the pack has no inquirer to send the question to"
    examples = [one for kind in purpose.answers for one in kind.examples]
    said = [
        *(one for limit in purpose.limits for one in (limit.question, limit.why, limit.instead)),
        *(one for limit in purpose.limits for one in limit.also),
        *examples,
        *(one.gets for one in purpose.answers if isinstance(one, Judge | Advise) and one.gets),
        purpose.description,
    ]
    if any(not one.strip() or not one.isprintable() for one in said):
        return "each part has to be plain words on one line"
    if any(not re.fullmatch(r"\w+", one) for one in purpose.urgent):
        return "each urgent word has to be one word"
    if any(_NAME.search(one) for one in said if one not in examples):
        return "only an example can have a name from the records in it"
    if len({_plain(one) for one in examples}) != len(examples):
        return "it has an example twice"
    refused = [_plain(one) for limit in purpose.limits for one in (limit.question, *limit.also)]
    if len(set(refused)) != len(refused):
        return "two limits are the same question"
    for one in (*examples, *(limit.instead for limit in purpose.limits)):
        if (limit := purpose.limit_on(one)) is not None:
            return f"it offers {one!r}, and refuses it with the limit {limit.question!r}"
    if own := next((one for one in said if purpose.asks_what_it_does(one)), None):
        return f"the harness answers {own!r} itself"
    return None


def unkept(pack: "PackSpec") -> list[str]:
    """Each example, limit and better question that doesn't do what the app's `Purpose` says, for
    an app's tests. The app's records have to be there, and no model runs: whether a model picks
    the right agent, and whether its answer is any good, is for `redoubt evals`."""
    if (purpose := pack.purpose) is None:
        return ["the pack has no purpose"]
    inquirer = None if pack.surface is None else pack.surface.inquirer

    def goes_to(question: str) -> str:
        """In the order of the page: the inquirer, then the reader."""
        if purpose.limit_on(question) is not None:
            return "a limit"
        if inquirer is not None and inquirer.hears(question) is not None:
            return "a look"
        reader = pack.agents[0].reader if pack.agents else None
        found = None if reader is None else reader.read(question, {}).sql
        if reader is None or found is None:
            return "nobody"
        try:
            reader.run(found)
        except ToolError as error:
            if error.outage:  # the database can't be reached, and the app did nothing wrong
                raise
            return "a query that fails"
        return "rules"

    wrong: list[str] = []
    filled = {id(kind): examples for kind, examples in purpose.filled()}
    for kind in purpose.answers:
        if len(filled.get(id(kind), [])) < len(kind.examples):
            wrong.append(f"{type(kind).__name__}: an example has a name that is not in the records")
        due = "rules" if isinstance(kind, LookUp) else "a look"
        for one in filled.get(id(kind), []):
            if (went := goes_to(one)) != due:
                wrong.append(f"{type(kind).__name__}: {one!r} goes to {went}, not {due}")
    for limit in purpose.limits:
        if (went := goes_to(limit.instead)) in ("nobody", "a query that fails"):
            wrong.append(f"Limit: {limit.instead!r} goes to {went}")
    return wrong
