"""Blocks of a screen that offer what to do next."""

from collections.abc import Sequence
from dataclasses import dataclass

from redoubt.surface.figures import Paragraph


@dataclass(frozen=True)
class Inquiry:
    """Something that the pack's agent can look into (`Inquirer`), offered beside the figure that
    raises it. The page starts nothing before the person presses the button."""

    label: str  # what was seen
    about: "Paragraph"  # the fact behind it
    pick: str  # what is looked into
    action: str  # what the button says
    here: bool = False  # the steps and the answer stand right here, and not on a page of their own


# Two views that every pack comes with, for `Suggested.opens`. web/src/views.ts has the same names.
IMPORT_VIEW, REVIEW_VIEW = "files", "review"


@dataclass(frozen=True)
class Suggested:
    """One thing that is worth doing now."""

    id: str  # what it is about. The page keeps it hidden by this, until it is loaded again
    label: str
    about: Paragraph  # the fact behind it
    action: str = ""  # what the button says. Without one, it is done where it stands
    opens: str = ""  # the view to do it in: one of the two above, or a screen of the pack
    owner: bool = False  # only an owner can do it, so nobody else is asked to


@dataclass(frozen=True)
class Suggestions:
    """What is worth doing now, the most useful first. The page shows the first few, and the next
    one when one of those is hidden."""

    label: str
    items: Sequence[Suggested]
    state: Paragraph  # where things stand, also when there is nothing to do
    none: str  # what to say when there is nothing. Empty when that can't be told
