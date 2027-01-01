"""What a pack may add to the web UI, in shapes the harness can show without knowing the domain.

The harness must not learn what a category is (rule 1 in CLAUDE.md). So a pack offers a queue of
items that each need a choice, simple forms that turn into proposals, a file importer, and screens
of figures. The server calls them and the browser draws them, all from these shapes. The words for
what the data is about come from the pack too (`Wording`). See ADR 0028.

Everything here is text, numbers and choices. Nothing a pack returns is treated as HTML.

One module for each subject. Each imports only from those above it in this list:

- `base`: what the others share
- `queue`, `forms`, `imports`: a queue of choices, forms, and adding a file
- `figures`, `sheets`, `grid`, `plans`: the blocks that a screen is made of
- `screen`: a screen, and how it reaches the browser
- `agent`: what an agent looks into, and what needs a person
- `pack`: `PackSurface`, all that an app offers the page
"""

from redoubt.surface.agent import (
    Cause,
    Drafted,
    Found,
    Happened,
    Inquirer,
    LookedAt,
    Need,
    Needs,
    News,
    Record,
    Source,
    Tally,
    Taught,
    Told,
    TrackRecord,
    found_json,
    told_json,
)
from redoubt.surface.base import Connection, SurfaceError
from redoubt.surface.figures import (
    Branch,
    Fact,
    Figure,
    Filters,
    Flow,
    Listing,
    Notice,
    Notices,
    Opens,
    Option,
    Paragraph,
    Past,
    Question,
    Row,
    RowAction,
    Step,
    Way,
    Word,
    typed,
    typed_in,
    typed_part,
)
from redoubt.surface.forms import (
    Draft,
    Form,
    FormField,
    Starting,
    StartingGroup,
    StartingGroups,
)
from redoubt.surface.grid import (
    Grid,
    GridCell,
    GridColumn,
    GridGroup,
    GridRow,
    Together,
)
from redoubt.surface.imports import (
    FileAdded,
    FileImporter,
    FilePreview,
    FileQuestion,
    FirstRows,
    Previews,
)
from redoubt.surface.pack import MAX_CALLED, THEMES, ColumnName, PackSurface, Tab, Theme, Wording
from redoubt.surface.plans import (
    IMPORT_VIEW,
    REVIEW_VIEW,
    Inquiry,
    Suggested,
    Suggestions,
)
from redoubt.surface.queue import (
    Guesses,
    LastSigned,
    Leading,
    NextTime,
    PutAside,
    QueueChoice,
    QueueItem,
    QueueView,
    ReviewQueue,
    Section,
    SignedChoices,
)
from redoubt.surface.screen import (
    BLOCK_NAMES,
    Answers,
    Block,
    Finds,
    Picks,
    Screen,
    ScreenView,
    screen_json,
)
from redoubt.surface.sheets import (
    Adding,
)

__all__ = [
    "BLOCK_NAMES",
    "IMPORT_VIEW",
    "MAX_CALLED",
    "REVIEW_VIEW",
    "THEMES",
    "Adding",
    "Answers",
    "Block",
    "Branch",
    "Cause",
    "ColumnName",
    "Connection",
    "Draft",
    "Drafted",
    "Fact",
    "Figure",
    "FileAdded",
    "FileImporter",
    "FilePreview",
    "FileQuestion",
    "Filters",
    "Finds",
    "FirstRows",
    "Flow",
    "Form",
    "FormField",
    "Found",
    "Grid",
    "GridCell",
    "GridColumn",
    "GridGroup",
    "GridRow",
    "Guesses",
    "Happened",
    "Inquirer",
    "Inquiry",
    "LastSigned",
    "Leading",
    "Listing",
    "LookedAt",
    "Need",
    "Needs",
    "News",
    "NextTime",
    "Notice",
    "Notices",
    "Opens",
    "Option",
    "PackSurface",
    "Paragraph",
    "Past",
    "Picks",
    "Previews",
    "PutAside",
    "Question",
    "QueueChoice",
    "QueueItem",
    "QueueView",
    "Record",
    "ReviewQueue",
    "Row",
    "RowAction",
    "Screen",
    "ScreenView",
    "Section",
    "SignedChoices",
    "Source",
    "Starting",
    "StartingGroup",
    "StartingGroups",
    "Step",
    "Suggested",
    "Suggestions",
    "SurfaceError",
    "Tab",
    "Tally",
    "Taught",
    "Theme",
    "Together",
    "Told",
    "TrackRecord",
    "Way",
    "Word",
    "Wording",
    "found_json",
    "screen_json",
    "told_json",
    "typed",
    "typed_in",
    "typed_part",
]
