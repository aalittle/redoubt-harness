"""What an app needs to measure itself with `redoubt evals`, on databases made for that.

Nothing else in an app should need these.
"""

from redoubt.db.bootstrap import (
    APP_ROLE,
)
from redoubt.db.settings import (
    SUPERUSER,
)
from redoubt.evals import (
    EvalRun,
    Score,
    Suite,
    add_person,
    approved_writes,
    lift_budgets,
    notes_in_use,
    people_rows,
)
from redoubt.injection import (
    sanitize,
)
from redoubt.memory import (
    KIND as NOTE,
)
from redoubt.memory import (
    MemberMemory,
    MemoryUnavailable,
    notes_for,
)
from redoubt.providers.base import (
    ChatRequest,
    ChatResponse,
)
from redoubt.providers.base import (
    Route as ProviderRoute,
)

__all__ = [
    "APP_ROLE",
    "NOTE",
    "SUPERUSER",
    "ChatRequest",
    "ChatResponse",
    "EvalRun",
    "MemberMemory",
    "MemoryUnavailable",
    "ProviderRoute",
    "Score",
    "Suite",
    "add_person",
    "approved_writes",
    "lift_budgets",
    "notes_for",
    "notes_in_use",
    "people_rows",
    "sanitize",
]
