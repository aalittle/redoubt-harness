"""What the page may send. Anything else in a body is refused."""

from typing import Annotated
from uuid import UUID

from pydantic import AfterValidator, BaseModel, ConfigDict, Field

from redoubt.approvals import How
from redoubt.chat import LONGEST
from redoubt.memory import MAX_TEXT
from redoubt.surface import QueueChoice, SignedChoices
from redoubt.tools import Role


def _storable(text: str) -> str:
    """Postgres can't store NUL, and half a surrogate pair can't be encoded at all."""
    if "\0" in text or any("\ud800" <= char <= "\udfff" for char in text):
        raise ValueError("the text holds a character that can't be stored")
    return text


Text = Annotated[str, AfterValidator(_storable)]


class Body(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ChooseMember(Body):
    member: UUID


class PersonBody(Body):
    name: Text = Field(max_length=200)
    role: Role


class RoleBody(Body):
    person: UUID
    was: Role  # as the page showed it
    role: Role


class ModelBody(Body):
    was: str = Field(max_length=40)  # as the page showed it
    to: str = Field(max_length=40)


class AboutBody(Body):
    """Only names. What stands there is read again on the server."""

    screen: Text = Field(max_length=200)
    pick: Text | None = Field(default=None, max_length=2000)
    row: Text | None = Field(default=None, max_length=200)  # None: the whole page


class ChatBody(Body):
    text: Text = Field(min_length=1, max_length=LONGEST, pattern=r"\S")
    about: AboutBody | None = None
    others: list[Text] = Field(default=[], max_length=20)  # the apps that it may look in besides
    chat: UUID | None = None  # the one that the page shows. Another tab can have opened another


class OneChatBody(Body):
    id: UUID


class DeleteChatBody(Body):
    id: UUID | None  # None: all of them


class Decision(Body):
    note: Text | None = Field(default=None, max_length=500)


class ChoiceBody(Body):
    id: Text = Field(max_length=100)
    current: Text | None = Field(max_length=200)
    choice: Text = Field(max_length=200)

    def value(self) -> QueueChoice:
        return QueueChoice(self.id, self.current, self.choice)


class DecideQueue(Body):
    items: list[ChoiceBody] = Field(min_length=1, max_length=20_000)


class DecideForNextTime(DecideQueue):
    values: dict[Text, Text]


class SignedBody(DecideQueue):
    how: How
    values: dict[Text, Text] | None = None

    def signed(self) -> SignedChoices:
        return SignedChoices(self.how, [item.value() for item in self.items], self.values)


class SignQueue(Body):
    signature: UUID  # made by the page, so that it can ask about it if the reply is lost
    signed: list[SignedBody] = Field(min_length=1, max_length=5000)
    changes: int = Field(ge=1)  # the number on the button


class TakeBack(Body):
    signature: UUID
    changes: int = Field(ge=1)  # as the page showed it


class GuessQueue(Body):
    asked: list[Text] = Field(max_length=20_000)


class RejectQueue(Body):
    ids: list[Text] = Field(min_length=1, max_length=20_000)


class FormBody(Body):
    values: dict[Text, Text]


class ImportBody(Body):
    values: dict[Text, Text]
    data: str = ""  # base64
    sure: bool = False  # the person has seen how their answers read this file
    name: Text = Field(default="", max_length=255)  # what the file is called
    on: int = 0  # the question they are at
    folder: Text = Field(default="", max_length=64)  # or the SHA-256 of a file in the folder
    seal: Text = Field(default="", max_length=64)  # of what they were shown is new in it


class LookBody(Body):
    pick: Text = Field(min_length=1, max_length=300)  # it can hold a question as it was typed


class FollowBody(LookBody):
    text: Text = Field(min_length=1, max_length=300)


class AskBody(Body):
    question: Text = Field(min_length=1, max_length=2000)
    corrections: dict[Text, Text] = Field(default_factory=dict[str, str])
    corrects: UUID | None = None  # the run these corrections are for


class NoteBody(Body):
    type: Text = Field(max_length=100)
    text: Text = Field(min_length=1, max_length=MAX_TEXT)
    private: bool = False  # for one agent only
