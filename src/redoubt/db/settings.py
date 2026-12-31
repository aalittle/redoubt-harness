"""Where the database is and how each role logs in."""

import hashlib
import hmac
import os
import stat
import sys
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

import psycopg
from dotenv import dotenv_values
from psycopg.rows import TupleRow

SUPERUSER = "postgres"
PACK_OWNER_PREFIX = "redoubt_pack_"  # and the pack's name: the role that owns its tables
READ_ROLE_PREFIX = "redoubt_read_"  # and the pack's name: what its read role should be called
SETUP_LOCK = 7_230_001  # any constant. Whoever changes how a database is set up takes this lock
CONNECT_SECONDS = 5  # a server that accepts and never answers would otherwise hang us for minutes
PLACEHOLDER_PASSWORD = "change-me"  # the value in .env.example


class SettingsError(Exception):
    """The configuration is missing or unusable. The message never contains a secret."""


@dataclass(frozen=True)
class DbSettings:
    host: str
    port: int
    database: str
    # repr=False keeps passwords out of the automatic repr, so logging or printing a
    # DbSettings, or a traceback that shows one, cannot leak them.
    secrets: Mapping[str, str] = field(repr=False)

    def password_for(self, role: str) -> str:
        if role.startswith((PACK_OWNER_PREFIX, READ_ROLE_PREFIX)):
            # Worked out, so that installing an app needs no new line in .env. It can't be turned
            # back into the owner's password, and the app's own login never sees either.
            owner = self.password_for("redoubt_owner")
            return hmac.new(owner.encode(), role.encode(), hashlib.sha256).hexdigest()
        name = f"{role.upper()}_PASSWORD"
        password = self.secrets.get(name)
        if not password or password == PLACEHOLDER_PASSWORD:
            raise SettingsError(f"set {name} in .env (see .env.example)")
        if not password.isascii():
            # Bootstrap compares passwords against stored SCRAM hashes without the Unicode
            # normalisation libpq applies. ASCII is unaffected by it, so the two always agree.
            raise SettingsError(f"{name} must be ASCII")
        return password

    def connect(
        self, role: str, *, database: str | None = None, autocommit: bool = False
    ) -> psycopg.Connection[TupleRow]:
        # Keyword arguments rather than a "postgresql://user:pass@host" string, which tends to
        # end up in logs and error messages.
        return psycopg.connect(
            host=self.host,
            port=self.port,
            dbname=database or self.database,
            user=role,
            password=self.password_for(role),
            autocommit=autocommit,
            connect_timeout=CONNECT_SECONDS,
        )


def _keep_private(env_file: Path) -> None:
    """Close the password file to other accounts on this computer. `cp .env.example .env` leaves it
    open, and refusing to start over that would only send the person to type the same command."""
    try:
        if not env_file.is_file() or not stat.S_IMODE(env_file.stat().st_mode) & 0o077:
            return
        env_file.chmod(0o600)
    except OSError:
        raise SettingsError(
            f"other accounts can read {env_file}, which holds the passwords, and Redoubt could not"
            f" change that. Run: chmod 600 {env_file}"
        ) from None
    print(
        f"Other accounts on this computer could read {env_file}, which holds the passwords."
        " It is private now.",
        file=sys.stderr,
    )


def load_settings() -> DbSettings:
    """Read `.env`; real environment variables win, as they do in Docker Compose."""
    env_file = Path(os.environ.get("REDOUBT_ENV_FILE", ".env"))
    _keep_private(env_file)
    from_file = {key: value for key, value in dotenv_values(env_file).items() if value is not None}
    merged = {**from_file, **os.environ}
    return DbSettings(
        host=merged.get("REDOUBT_DB_HOST", "127.0.0.1"),
        port=int(merged.get("REDOUBT_DB_PORT", "5432")),
        database=merged.get("REDOUBT_DATABASE", "redoubt"),
        secrets=merged,
    )
