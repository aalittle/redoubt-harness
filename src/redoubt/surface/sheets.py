"""The block of a screen that adds a row to what it lists."""

from collections.abc import Sequence
from dataclasses import dataclass

from redoubt.surface.forms import FormField


@dataclass(frozen=True)
class Adding:
    """Adds one more to what the page lists, at its end. If the form's change has an `undo`, it is
    saved on the press. Only an owner sees it."""

    label: str
    form: str
    fields: Sequence[FormField]
    does: str  # what the button says
    note: str  # what it changes, so that it is known before the press
