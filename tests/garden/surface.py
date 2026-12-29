"""What the garden app shows in the web page: something of every kind that the server has a place
for, as small as it can be."""

import re
from collections.abc import Callable, Mapping, Sequence
from datetime import datetime
from decimal import Decimal
from hashlib import sha256
from pathlib import Path
from uuid import UUID

from garden.kinds import CROPS_TAKEN_BACK, SIGNED_TAKEN_BACK, Connection
from garden.screens import GardenLetter, GardenScreen, PickingScreen
from garden.work import ask_for, ask_model, do_now, job
from redoubt.app import (
    Applied,
    Caller,
    HouseholdError,
    Member,
    ModelProvider,
    Outcome,
    PackSpec,
    create_household,
    finish_import,
    household_id,
    identify,
    imports_since,
    last_applied,
    start_import,
    written_since,
)
from redoubt.app.screens import (
    Cause,
    Draft,
    Elsewhere,
    FileAdded,
    FilePreview,
    FileQuestion,
    FormField,
    Found,
    Guesses,
    Happened,
    Heard,
    LastSigned,
    LookedAt,
    NextTime,
    Opens,
    Option,
    PackSurface,
    QueueChoice,
    QueueItem,
    QueueView,
    Record,
    SignedChoices,
    StartingGroup,
    StartingGroups,
    SurfaceError,
    Told,
    Wording,
)

BED_KINDS = ("raised", "ground")


def owner_only(member: Member) -> None:
    if member.role != "owner":
        raise SurfaceError("only an owner may do this")


def _last(found: Applied | None) -> LastSigned | None:
    return None if found is None else LastSigned(found.id, found.at, found.by, found.changes)


# --- importing ---


def save_rows(
    conn: Connection, by: UUID | None, data: bytes, kind: str, rows: Sequence[tuple[str, int, str]]
) -> tuple[UUID, list[str]]:
    """The import, and the id of each harvest."""
    ids: list[str] = []
    with conn.transaction():
        if by is None:
            by = create_household(conn, "Garden", "owner", "synthetic")
        batch = start_import(conn, by, sha256(data).hexdigest(), "garden", len(rows))
        home = household_id(conn)
        for bed, grams, note in rows:
            conn.execute(
                "insert into bed (household_id, name, kind) select %s, %s, %s"
                " where not exists (select 1 from bed where name = %s)",
                (home, bed, kind, bed),
            )
            made = conn.execute(
                "insert into harvest (bed_id, grams, raw_note, note, import_batch)"
                " select id, %s, %s, %s, %s from bed where name = %s returning id",
                (grams, note, note, batch, bed),
            ).fetchall()
            ids += [str(row[0]) for row in made]
        finish_import(conn, batch, added=len(ids), superseded=0)
    return batch, ids


class HarvestImporter:
    """Lines of `bed,grams,note`. It has to be told what kind of beds they are."""

    title = "Import a list of harvests"
    intro = "One line for each harvest."
    endings = (".csv",)

    def questions(self, conn: Connection) -> int:
        return 3  # which file, what beds, and the first list

    def run(
        self,
        conn: Connection,
        member: Member | None,
        trace_root: Path,
        data: bytes,
        values: Mapping[str, str],
        sure: bool = False,
        *,
        name: str = "",
        on: int = 0,
        watch: Callable[[int, int], object] = lambda _done, _of: None,
    ) -> FileAdded | FileQuestion:
        by = None if member is None else member.id
        lines = data.decode(errors="replace").splitlines()
        rows = [re.fullmatch(r"([^,]+),(-?\d+),(.+)", line) for line in lines]
        read = [(row[1], int(row[2]), row[3]) for row in rows if row is not None]
        kind = values.get("kind")
        if read and len(read) == len(lines) and not (kind and sure):
            reads = [f"{bed}, a {kind} bed: {note}" for bed, _, note in read] if kind else []
            row = [("Bed", read[0][0]), ("Note", read[0][2])]
            kinds = [FormField("kind", "Kind of bed", options=BED_KINDS, default=kind or "")]
            title = f"What beds are in {name}?" if name else "What beds are these?"
            return FileQuestion(title, "", row, kinds, reads, of=3)

        def work() -> tuple[tuple[UUID, list[str]], str]:
            if len(read) < len(lines) or not read or kind not in BED_KINDS:
                raise SurfaceError("this is not a list of harvests")
            try:
                watch(0, len(read))
                batch, ids = save_rows(conn, by, data, kind, read)
                watch(len(ids), len(read))
            except HouseholdError as error:
                raise SurfaceError(str(error)) from None
            return (batch, ids), f"imported {len(ids)} harvests"

        batch, ids = job(trace_root, by, "import harvests", work)
        if member is not None:  # nobody has a crop before the first file
            suggest_crops(conn)
        return FileAdded(str(batch), f"{len(ids)} harvests are in.", "", ids)

    def look(
        self, conn: Connection, member: Member | None, data: bytes, values: Mapping[str, str]
    ) -> FilePreview:
        rows = [line.split(",") for line in data.decode(errors="replace").splitlines()]
        return FilePreview(f"{len(rows)} new harvests", (), ("Bed", "Grams", "Note"), rows)


# --- sorting harvests into crops ---


def suggest_crops(conn: Connection) -> int:
    """A crop for each harvest whose note has its name or its hint, unless a person said no."""
    with conn.transaction():
        return conn.execute(
            "insert into crop_guess (harvest_id, crop_id, source)"
            " select h.id, min(c.id), 'rule' from harvest h join crop c"
            " on position(lower(c.name) in lower(h.note)) > 0"
            " or position(lower(c.hint) in lower(h.note)) > 0"
            " where h.crop_id is null group by h.id on conflict do nothing"
        ).rowcount


class CropQueue:
    title = "Crops"

    def view(self, conn: Connection) -> QueueView:
        rows = conn.execute(
            "select h.id, h.note, b.name, h.grams, c.name, g.source from harvest h"
            " join bed b on b.id = h.bed_id"
            " left join crop_guess g on g.harvest_id = h.id and g.status = 'pending'"
            " left join crop c on c.id = g.crop_id"
            " where h.crop_id is null order by c.name nulls last, h.note, h.id"
        ).fetchall()
        items = [
            QueueItem(
                id=str(row[0]),
                group=row[1],
                label=row[1],
                detail=f"{row[2]}, {row[3]} g",
                current=None,
                suggested=row[4],
                source=row[5] or "",
                confidence=None,
                guess=row[5] == "model",
            )
            for row in rows
        ]
        crops = conn.execute("select name from crop order by name").fetchall()
        return QueueView(items, [row[0] for row in crops])

    def refresh(self, conn: Connection, member: Member, trace_root: Path) -> str:
        def work() -> tuple[int, str]:
            made = suggest_crops(conn)
            return made, f"suggested {made} crops"

        made = job(trace_root, member.id, "look for crops", work)
        return f"{made} suggested"

    def guess(
        self,
        conn: Connection,
        member: Member,
        trace_root: Path,
        pack: PackSpec,
        provider: ModelProvider,
        master_key: bytes,
        asked: Sequence[str],
    ) -> Guesses:
        view = self.view(conn)
        if not view.choices:
            raise SurfaceError("there are no crops to choose from yet")
        open_ = [item for item in view.items if item.suggested is None and item.group not in asked]
        if not open_:
            return Guesses(0, 0, [], 0)
        notes = "\n".join(f"{n}: {item.label}" for n, item in enumerate(open_, 1))
        caller = identify(conn, member, "web")
        said = ask_model(notes, conn, caller, trace_root, pack, provider, master_key)
        found = re.findall(r"(?m)^(\d+): (.+)$", said.answer or "")
        made = 0
        for number, crop in found:
            if crop in view.choices and int(number) <= len(open_):
                conn.execute(
                    "insert into crop_guess (harvest_id, crop_id, source)"
                    " select %s, id, 'model' from crop where name = %s",
                    (open_[int(number) - 1].id, crop),
                )
                made += 1
        return Guesses(made, len(open_) - made, [i.group for i in open_], 0, said.error)

    def decide(
        self, conn: Connection, member: Member, trace_root: Path, choices: Sequence[QueueChoice]
    ) -> Outcome:
        owner_only(member)
        return do_now(conn, member, trace_root, "file_harvests", _filed(choices), len(choices))

    def correct(
        self, conn: Connection, member: Member, trace_root: Path, choices: Sequence[QueueChoice]
    ) -> tuple[Outcome, UUID | None]:
        outcome = self.decide(conn, member, trace_root, choices)
        hint = self.next_time(conn, choices)
        if outcome.status != "done" or hint is None:
            return outcome, None
        return outcome, ask_for(conn, member, trace_root, "add_hint", hint.values, 1)

    def next_time(self, conn: Connection, choices: Sequence[QueueChoice]) -> NextTime | None:
        row = conn.execute("select note from harvest where id = %s", (choices[0].id,)).fetchone()
        crop = choices[0].choice
        if row is None or crop.lower() in row[0].lower():
            return None
        word = row[0].split()[0]
        return NextTime("Remember it", [(word, crop)], {"crop": crop, "word": word})

    def decide_for_next_time(
        self,
        conn: Connection,
        member: Member,
        trace_root: Path,
        choices: Sequence[QueueChoice],
        values: Mapping[str, str],
    ) -> Outcome:
        owner_only(member)
        shown = self.next_time(conn, choices)
        if shown is None or shown.values != values:
            raise SurfaceError("the word to remember has changed since")
        parts = [
            {"kind": "file_harvests", "payload": _filed(choices)},
            {"kind": "add_hint", "payload": dict(values)},
        ]
        changes = len(choices) + 1
        return do_now(conn, member, trace_root, "file_and_add_hint", {"parts": parts}, changes)

    def add_next_time(
        self,
        conn: Connection,
        member: Member,
        trace_root: Path,
        choices: Sequence[QueueChoice],
        values: Mapping[str, str],
    ) -> Outcome:
        owner_only(member)
        shown = self.next_time(conn, choices)
        if shown is None or shown.values != values:
            raise SurfaceError("the word to remember has changed since")
        return do_now(conn, member, trace_root, "add_hint", dict(values), 1)

    def sign(
        self,
        conn: Connection,
        member: Member,
        trace_root: Path,
        signature: UUID,
        signed: Sequence[SignedChoices],
        changes: int,
    ) -> Outcome:
        parts = [
            {"kind": "file_harvests", "how": one.how, "payload": _filed(one.choices)}
            for one in signed
        ]
        return do_now(conn, member, trace_root, "sign", {"parts": parts}, changes, signature)

    def last_signed(self, conn: Connection) -> LastSigned | None:
        return _last(last_applied(conn, "sign", SIGNED_TAKEN_BACK))

    def take_back(
        self, conn: Connection, member: Member, trace_root: Path, signature: UUID, changes: int
    ) -> Outcome:
        payload = {"change": str(signature)}
        return do_now(conn, member, trace_root, "take_back", payload, changes)

    def reject(self, conn: Connection, member: Member, trace_root: Path, ids: Sequence[str]) -> int:
        def work() -> tuple[int, str]:
            done = conn.execute(
                "update crop_guess set status = 'rejected'"
                " where status = 'pending' and harvest_id::text = any(%s)",
                (list(ids),),
            ).rowcount
            return done, f"{member.id} rejected {done} crops"

        return job(trace_root, member.id, "reject crops", work)


def _filed(choices: Sequence[QueueChoice]) -> dict[str, object]:
    items = [{"harvest": one.id, "was": one.current, "crop": one.choice} for one in choices]
    return {"items": items}


# --- forms ---


class CropForm:
    name = "crop"
    title = "Add crops"

    def fields(self, conn: Connection) -> Sequence[FormField]:
        return [FormField("names", "Names", "Separate several with commas.")]

    def draft(self, conn: Connection, values: Mapping[str, str]) -> Draft:
        names = [name.strip() for name in values.get("names", "").split(",") if name.strip()]
        return Draft("add_crops", {"names": names}, len(names))


class RemoveCropsForm:
    name = "remove_crops"
    title = "Take the last crops out again"

    def fields(self, conn: Connection) -> Sequence[FormField]:
        return []

    def draft(self, conn: Connection, values: Mapping[str, str]) -> Draft:
        return Draft("remove_crops", {"change": values.get("change", "")})

    def last(self, conn: Connection) -> LastSigned | None:
        return _last(last_applied(conn, "add_crops", CROPS_TAKEN_BACK))


class FirstCrops:
    title = "Your crops"
    form = "crop"

    def __init__(self) -> None:
        self.suggested: list[str] = []

    def view(self, conn: Connection) -> StartingGroups | None:
        have = conn.execute("select count(*) from crop").fetchone()
        if have != (0,):
            return None
        names = self.suggested or ["Beans", "Leeks"]
        groups = [StartingGroup(name, "from your notes") for name in names]
        return StartingGroups("first", "A list to change.", groups, (), bool(self.suggested))

    def suggest(
        self,
        conn: Connection,
        member: Member,
        trace_root: Path,
        pack: PackSpec,
        provider: ModelProvider,
        master_key: bytes,
        watch: Callable[[int, int], bool],
    ) -> str:
        caller = identify(conn, member, "web")
        said = ask_model("crops?", conn, caller, trace_root, pack, provider, master_key)
        if said.answer is None:
            raise SurfaceError(said.error or "the model said nothing")
        if not watch(1, 1):
            return "Stopped."
        self.suggested = said.answer.splitlines()
        return ""


# --- typing, and looking into something ---

BEDS = ("north", "south")


def bed_in(text: str) -> str | None:
    return next((bed for bed in BEDS if bed in text.lower()), None)


class AskingScreen(PickingScreen):
    """The garden, with a bed to name in words."""

    name = "asking"
    title = "Ask"

    def hear(self, text: str) -> Heard:
        bed = bed_in(text)
        if bed is None:
            note = "It names no bed."
            return Heard(None, note=note, declined=True, title="Which bed?", model=True)
        return Heard(bed, said=f"the {bed} bed")

    def read(
        self,
        text: str,
        conn: Connection,
        caller: Caller,
        trace_root: Path,
        pack: PackSpec,
        provider: ModelProvider,
        master_key: bytes,
    ) -> Heard:
        said = ask_model(text, conn, caller, trace_root, pack, provider, master_key)
        return self.hear(said.answer or "")


class BedInquirer:
    """Looks into why a bed gave what it did. Code weighs it, and the model says why."""

    title = "Garden agent"
    about = "It looks into one bed."
    checks = (("weigh", "How much came from the bed."),)
    suite = "beds"

    def asks(self, pick: str) -> str | None:
        return f"Why did the {pick} bed give so much?" if pick in BEDS else None

    def ways(self, pick: str) -> Sequence[Option]:
        return [Option(bed, f"The {bed} bed") for bed in BEDS]

    def opens(self, pick: str) -> Opens | None:
        return None

    def hears(self, text: str) -> str | None:
        return bed_in(text) if text.lower().startswith("why") else None

    def suggests(self, pick: str) -> Sequence[str]:
        return ["How much was it?"]

    def look_into(
        self,
        pick: str,
        conn: Connection,
        caller: Caller,
        trace_root: Path,
        pack: PackSpec,
        provider: ModelProvider | None,
        master_key: bytes,
        tell: Callable[[Sequence[LookedAt]], None],
        stopped: Callable[[], bool],
    ) -> Found | None:
        def weigh() -> tuple[tuple[UUID, int], str]:
            row = conn.execute(
                "select coalesce(sum(grams), 0)::bigint from harvest h join bed b"
                " on b.id = h.bed_id where lower(b.name) = %s",
                (pick,),
            ).fetchone()
            assert row is not None
            return (UUID(int=0), row[0]), f"weighed the {pick} bed"

        _, grams = job(trace_root, caller.membership_id, "weigh a bed", weigh)
        steps = [LookedAt("Weighed the bed", f"{grams} g", False)]
        tell(steps)
        why, run_id = "Not looked into", caller.session_id
        if provider is not None:
            question = f"Why did the {pick} bed give {grams} g?"
            said = ask_model(
                question, conn, caller, trace_root, pack, provider, master_key, stopped
            )
            if said.answer is None:
                raise SurfaceError(said.error or "the model said nothing")
            why, run_id = said.answer, said.run_id
        if stopped():
            return None
        size = Decimal(grams)
        cause = Cause(why, size, f"{grams} g", guess=provider is not None)
        left = Cause("The rest", Decimal(0), "0 g")
        whole = [("In all", f"{grams} g")]
        return Found(run_id, f"The {pick} bed", [cause], left, whole, provider is not None)

    def follow(
        self,
        pick: str,
        about: Found,
        earlier: Sequence[Told],
        text: str,
        conn: Connection,
        caller: Caller,
        trace_root: Path,
        pack: PackSpec,
        provider: ModelProvider | None,
        master_key: bytes,
        stopped: Callable[[], bool],
    ) -> Told | None:
        if text.lower().startswith("how much"):
            said = f"{about.causes[0].value}, after {len(earlier)} other questions"
            return Told(about.run_id, said, about.sums, "the weight", by_agent=False)
        if provider is None:
            raise SurfaceError("no rule can read that")
        answer = ask_model(text, conn, caller, trace_root, pack, provider, master_key, stopped)
        if stopped():
            return None
        return Told(answer.run_id, answer.answer or "", [], "as you typed it", by_agent=True)


# --- the rest ---


class GardenRecord:
    def read(self, conn: Connection) -> Record:
        return Record(limits=[("Beds it may look into", "two")])


class GardenNews:
    def since(
        self, conn: Connection, member: UUID, seen: datetime, started: datetime
    ) -> Sequence[Happened]:
        news = [
            Happened("Harvests were imported", "you" if one.by == member else one.by_name)
            for one in imports_since(conn, member, seen, started)
        ]
        for one in written_since(conn, member, seen, started, ["crop"]):
            who = "you" if one.by == member else one.by_name
            news.append(Happened(f"{(one.change.after or {}).get('name')} was added", who))
        return news


def _elsewhere(text: str) -> Elsewhere | None:
    return Elsewhere("asking", "Ask about a bed") if bed_in(text) else None


def build_surface() -> PackSurface:
    return PackSurface(
        called="Allotment",
        letter=GardenLetter(),
        asking=AskingScreen(),
        queue=CropQueue(),
        forms=(CropForm(), RemoveCropsForm()),
        teaches=(CropForm.name,),
        importer=HarvestImporter(),
        starting=FirstCrops(),
        screens=(GardenScreen(),),
        record=GardenRecord(),
        inquirer=BedInquirer(),
        news=GardenNews(),
        wording=Wording("How much did the beans give?", "harvest", "note", "crop or hint"),
        elsewhere=_elsewhere,
    )
