"""Everything an app may use from the harness, with `redoubt.app.screens` and `redoubt.app.evals`.

An app imports nothing else from `redoubt`: any other module can change without notice. A change
here that could break an app raises INTERFACE in `redoubt/apps.py`. The harness itself never
imports this. See docs/adr/0100-one-public-interface-for-apps.md.
"""

from redoubt import (
    __version__ as HARNESS_VERSION,
)
from redoubt.agents import (
    AgentSpec,
    AnyTool,
    ChatPart,
    MemoryType,
    PackSpec,
    RoutingPolicy,
)
from redoubt.approvals import (
    ApplyContext,
    ApplyError,
    Change,
    How,
    NotNow,
    Outcome,
    ProposalError,
    ProposalKind,
    Signable,
    approve,
    create_proposal,
    reject,
    signature,
    take_place_of,
    together,
)
from redoubt.ask import (
    BUDGET_REACHED,
    NO_MEMBER,
    NO_SESSION,
    Caller,
    ask_purpose,
    identify,
    one_line,
    report_purpose,
    run_question,
    run_reading,
    trace_dir,
)
from redoubt.db.command import (
    command_connection,
)
from redoubt.db.errors import (
    LOST_WHILE_SAVING,
    database_errors_traced,
    describe,
    is_lost,
)
from redoubt.db.packs import (
    PackDb,
)
from redoubt.db.settings import (
    DbSettings,
    SettingsError,
    load_settings,
)
from redoubt.general import GENERAL, NOT_CHECKED, General, general_knowledge
from redoubt.history import (
    Applied,
    Asked,
    TakenBackBy,
    Written,
    asked,
    changed_since,
    changes_of,
    last_applied,
    last_written,
    still_applied,
    written_at,
    written_since,
)
from redoubt.household import (
    HouseholdError,
    Origin,
    create_household,
    first_owner,
    household_id,
    lock_household,
)
from redoubt.imports import (
    Imported,
    changes_of_import,
    finish_import,
    import_profiles,
    imports_since,
    log_import,
    skipped_later,
    start_import,
    written_after_import,
)
from redoubt.loop import (
    Limits,
    RunResult,
)
from redoubt.members import (
    Member,
    MemberError,
    find_member,
)
from redoubt.memory import (
    memory_kind,
    suggest_tool,
)
from redoubt.providers.base import (
    ModelProvider,
)
from redoubt.providers.choice import (
    chosen_model,
    local_model,
)
from redoubt.providers.local_server import (
    add_server_options,
)
from redoubt.purpose import Act, Advise, Judge, Limit, LookUp, Purpose, unkept
from redoubt.query_isolation import (
    MAX_READING_CHARS,
    QueryError,
    QueryResult,
    QueryTimedOut,
    QueryUnavailable,
    ReadLogin,
    read_only,
    run_generated_sql,
)
from redoubt.reading import (
    CorrectionError,
    Reading,
    ReadingField,
    ReadingUnavailable,
    Source,
)
from redoubt.review import (
    labelled,
)
from redoubt.sessions import (
    Surface,
)
from redoubt.signing import (
    derive_key,
    load_or_create_key,
)
from redoubt.sorting import Sorted, limited, sort_question
from redoubt.tools import (
    Proposal,
    Role,
    Table,
    Tool,
    ToolContext,
    ToolError,
    ToolResult,
)
from redoubt.trace import (
    Blocked,
    ErrorEvent,
    Notice,
    RouteEvent,
    RunEnd,
    RunStart,
    SavedWithoutTrace,
    ToolCallEvent,
    ToolResultEvent,
    TraceError,
    TraceWriter,
    already_saved,
    trace_path,
)

__all__ = [
    "BUDGET_REACHED",
    "GENERAL",
    "HARNESS_VERSION",
    "LOST_WHILE_SAVING",
    "MAX_READING_CHARS",
    "NOT_CHECKED",
    "NO_MEMBER",
    "NO_SESSION",
    "Act",
    "Advise",
    "AgentSpec",
    "AnyTool",
    "Applied",
    "ApplyContext",
    "ApplyError",
    "Asked",
    "Blocked",
    "Caller",
    "Change",
    "ChatPart",
    "CorrectionError",
    "DbSettings",
    "ErrorEvent",
    "General",
    "HouseholdError",
    "How",
    "Imported",
    "Judge",
    "Limit",
    "Limits",
    "LookUp",
    "Member",
    "MemberError",
    "MemoryType",
    "ModelProvider",
    "NotNow",
    "Notice",
    "Origin",
    "Outcome",
    "PackDb",
    "PackSpec",
    "Proposal",
    "ProposalError",
    "ProposalKind",
    "Purpose",
    "QueryError",
    "QueryResult",
    "QueryTimedOut",
    "QueryUnavailable",
    "ReadLogin",
    "Reading",
    "ReadingField",
    "ReadingUnavailable",
    "Role",
    "RouteEvent",
    "RoutingPolicy",
    "RunEnd",
    "RunResult",
    "RunStart",
    "SavedWithoutTrace",
    "SettingsError",
    "Signable",
    "Sorted",
    "Source",
    "Surface",
    "Table",
    "TakenBackBy",
    "Tool",
    "ToolCallEvent",
    "ToolContext",
    "ToolError",
    "ToolResult",
    "ToolResultEvent",
    "TraceError",
    "TraceWriter",
    "Written",
    "add_server_options",
    "already_saved",
    "approve",
    "ask_purpose",
    "asked",
    "changed_since",
    "changes_of",
    "changes_of_import",
    "chosen_model",
    "command_connection",
    "create_household",
    "create_proposal",
    "database_errors_traced",
    "derive_key",
    "describe",
    "find_member",
    "finish_import",
    "first_owner",
    "general_knowledge",
    "household_id",
    "identify",
    "import_profiles",
    "imports_since",
    "is_lost",
    "labelled",
    "last_applied",
    "last_written",
    "limited",
    "load_or_create_key",
    "load_settings",
    "local_model",
    "lock_household",
    "log_import",
    "memory_kind",
    "one_line",
    "read_only",
    "reject",
    "report_purpose",
    "run_generated_sql",
    "run_question",
    "run_reading",
    "signature",
    "skipped_later",
    "sort_question",
    "start_import",
    "still_applied",
    "suggest_tool",
    "take_place_of",
    "together",
    "trace_dir",
    "trace_path",
    "unkept",
    "written_after_import",
    "written_at",
    "written_since",
]
