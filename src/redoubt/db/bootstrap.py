"""`redoubt db bootstrap`: the roles and the database. Runs as the Postgres superuser.

This is Python rather than a migration because roles belong to the whole server, not to one
database, and because only a superuser may change them.

Every step reads the current state first and changes only what differs. So a second run writes
nothing at all, and a role that has drifted (say, someone made it a superuser) is put right.
"""

import base64
import hashlib
import hmac
import logging
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from itertools import combinations
from typing import LiteralString

import psycopg
from psycopg import sql
from psycopg.rows import TupleRow

from redoubt.apps import PACK_NAME
from redoubt.db.moving import MovingError, move, to_move
from redoubt.db.packs import PackDb
from redoubt.db.settings import PACK_OWNER_PREFIX, SUPERUSER, DbSettings

logger = logging.getLogger(__name__)

OWNER_ROLE = "redoubt_owner"
APP_ROLE = "redoubt_app"
MAINT_ROLE = "redoubt_maint"
PUBLIC_SCHEMA = "public"  # the harness's own tables

# The harness's tables, all in `public`. A test compares this with what the migrations make.
HARNESS_TABLES = frozenset(
    {
        "app_user",
        "approval",
        "budget_cap",
        "budget_ledger",
        "capability_token",
        "chat",
        "chat_turn",
        "household",
        "import_batch",
        "installed_app",
        "membership",
        "memory_change",
        "memory_entry",
        "proposal",
        "run",
        "schema_migrations",
        "session",
        "visit",
        "write_log",
    }
)
# Whoever may write a function can have it run by somebody with more rights: a trigger or a check
# runs it as the role that saves the row. So only the harness may use these.
TRUSTED_LANGUAGES = ("plpgsql", "sql")

# Login settings for every pack's read role. The first four the role can change for itself, so
# they are defence in depth; see technical-design §2 for what actually holds. The last three only
# a superuser can change. Without track_activities = off, one generated query could read another's
# text in pg_stat_activity. Without log_min_error_statement, a failing query lands in the server
# log along with whatever data it held.
READ_ROLE_SETTINGS = {
    "default_transaction_read_only": "on",
    "statement_timeout": "5s",
    "idle_in_transaction_session_timeout": "10s",
    "work_mem": "16MB",
    "temp_file_limit": "100MB",
    "track_activities": "off",
    "log_min_error_statement": "panic",
}
READ_ROLE_CONNECTION_LIMIT = 2

# Every role can run these through PUBLIC, and no Redoubt role needs them.
# - Kill or cancel other sessions of the same role. (The harness's timer cancels through the
#   protocol, which does not go through these functions.)
# - Write to the WAL even in a read-only transaction.
# - Hold a lock past ROLLBACK, which could block the migration runner. The transaction-scoped
#   advisory locks stay, because they end with the transaction.
# - Create large objects, which outlive the session and have no row-level security.
# - Run a query given as text (query_to_xml and its family, ts_stat, ts_rewrite), which nothing that
#   reads the outer SQL would see.
# - Ignore a cancel for as long as they like (the XPath functions), holding one of the read role's
#   two connections after the harness has given up.
# - Use up a transaction id on every call, even in a read-only transaction.
# - Set the seed that later random() calls use.
REVOKED_FUNCTIONS = (
    "pg_cancel_backend",
    "pg_terminate_backend",
    "pg_logical_emit_message",
    "pg_advisory_lock",
    "pg_advisory_lock_shared",
    "pg_try_advisory_lock",
    "pg_try_advisory_lock_shared",
    "lo_creat",
    "lo_create",
    "lo_from_bytea",
    "query_to_xml",
    "query_to_xmlschema",
    "query_to_xml_and_xmlschema",
    "cursor_to_xml",
    "cursor_to_xmlschema",
    "table_to_xml",
    "table_to_xmlschema",
    "table_to_xml_and_xmlschema",
    "schema_to_xml",
    "schema_to_xmlschema",
    "schema_to_xml_and_xmlschema",
    "database_to_xml",
    "database_to_xmlschema",
    "database_to_xml_and_xmlschema",
    "xpath",
    "xpath_exists",
    "xmlexists",
    "pg_current_xact_id",
    "txid_current",
    "setseed",
    "ts_stat",
    "ts_rewrite",
)


class BootstrapError(Exception):
    """The server is in a state bootstrap will not fix by itself."""


@dataclass(frozen=True)
class RoleSpec:
    name: str
    bypass_rls: bool = False
    connection_limit: int = -1  # -1 means no limit
    # A plain `= {}` here is the mutable-default trap: every instance would share one dict.
    # default_factory builds a new one each time. Python's dataclass refuses the plain form.
    settings: Mapping[str, str] = field(default_factory=dict[str, str])


def role_specs(packs: Sequence[PackDb]) -> list[RoleSpec]:
    # A pack names its own read role, and that role gets read-only settings. Naming a harness role
    # or another pack's role would break the rule that each read role sees one schema.
    for pack in packs:
        if pack.read_role in (OWNER_ROLE, APP_ROLE, MAINT_ROLE, SUPERUSER) or (
            pack.read_role.startswith((PACK_OWNER_PREFIX, "pg_"))
        ):
            raise BootstrapError(
                f"{pack.name} can't read through the login {pack.read_role}: each app needs its own"
            )
        if PACK_NAME.fullmatch(pack.name) is None or pack.name == "harness":
            raise BootstrapError(f"a pack can't be called {pack.name!r}")
    _refuse_shared_names(packs)
    schemas = [
        PUBLIC_SCHEMA,
        "information_schema",
        *(p.schema for p in packs),
        *(p.read_schema for p in packs),
    ]
    if len(set(schemas)) != len(schemas) or any(name.startswith("pg_") for name in schemas):
        raise BootstrapError(f"each pack needs its own name and read schema, got {schemas}")
    return [
        RoleSpec(OWNER_ROLE),
        RoleSpec(APP_ROLE),
        RoleSpec(MAINT_ROLE, bypass_rls=True),
        *(
            RoleSpec(
                pack.read_role,
                connection_limit=READ_ROLE_CONNECTION_LIMIT,
                settings=READ_ROLE_SETTINGS,
            )
            for pack in packs
        ),
        # Two, for two runs of the migrations at once. Nothing else logs in as this.
        *(RoleSpec(pack.owner_role, connection_limit=2) for pack in packs),
    ]


def _refuse_shared_names(packs: Sequence[PackDb]) -> None:
    """Through one login or schema, a query of one app could read the other's data."""
    for first, second in combinations(packs, 2):
        both = [
            *([f"the login {first.read_role}"] if first.read_role == second.read_role else []),
            *(
                [f"the schema {first.read_schema}"]
                if first.read_schema == second.read_schema
                else []
            ),
        ]
        if both:
            raise BootstrapError(
                f"{first.name} and {second.name} can't be in one Redoubt: both read through"
                f" {' and '.join(both)}. One of them needs a version with names of its own"
            )


def bootstrap(
    settings: DbSettings, packs: Sequence[PackDb], save: Callable[[], object] = lambda: None
) -> list[str]:
    """Bring roles and the database to the wanted state. Returns what changed; [] is a no-op.

    `save` makes a backup. It is called only if an app is about to read through other names than
    before, and once the roles can log in."""
    specs = role_specs(packs)
    # Fail on a missing password before touching anything.
    passwords = {spec.name: settings.password_for(spec.name) for spec in specs}

    changes: list[str] = []
    # autocommit because CREATE DATABASE cannot run inside a transaction.
    with settings.connect(SUPERUSER, database="postgres", autocommit=True) as conn:
        for spec in specs:
            changes += _ensure_role(conn, spec, passwords[spec.name])
        for pack in packs:
            changes += _reset_stored_settings(conn, pack.owner_role)
        changes += _ensure_database(conn, settings.database)
        changes += _ensure_database_privileges(
            conn, settings.database, [s.name for s in specs if s.name != OWNER_ROLE]
        )
    # Function privileges live inside each database, so this one needs its own connection.
    with settings.connect(SUPERUSER, autocommit=True) as conn:
        if moves := to_move(conn, packs):
            save()
            for one in moves:
                try:
                    changes += move(conn, one, {pack.read_role for pack in packs})
                except MovingError as error:
                    raise BootstrapError(str(error)) from error
        changes += _ensure_function_privileges(conn)
        changes += _ensure_language_privileges(conn)
        for pack in packs:
            changes += _ensure_pack_schemas(conn, pack)
        changes += ensure_search_path(conn, settings.database, packs)
    for change in changes:
        logger.info("bootstrap: %s", change)
    return changes


def _ensure_role(conn: psycopg.Connection[TupleRow], spec: RoleSpec, password: str) -> list[str]:
    changes: list[str] = []
    role = sql.Identifier(spec.name)
    row = conn.execute(
        """
        select rolsuper, rolcreatedb, rolcreaterole, rolreplication, rolcanlogin, rolbypassrls,
               rolconnlimit, rolpassword,
               coalesce((select setconfig from pg_db_role_setting s
                         where s.setrole = a.oid and s.setdatabase = 0), '{}')
        from pg_authid a where rolname = %s
        """,
        (spec.name,),
    ).fetchone()

    wanted = (False, False, False, False, True, spec.bypass_rls, spec.connection_limit)
    attributes = sql.SQL(
        "nosuperuser nocreatedb nocreaterole noreplication login {bypass} connection limit {limit}"
    ).format(
        bypass=sql.SQL("bypassrls" if spec.bypass_rls else "nobypassrls"),
        limit=sql.Literal(spec.connection_limit),
    )

    if row is None:
        _set_password_statement(
            conn,
            sql.SQL("create role {role} {attributes} password {verifier}"),
            role,
            attributes,
            spec.name,
            password,
        )
        changes.append(f"created role {spec.name}")
        current_config: list[str] = []
    else:
        if tuple(row[:7]) != wanted:
            conn.execute(
                sql.SQL("alter role {role} {attributes}").format(role=role, attributes=attributes)
            )
            changes.append(f"corrected attributes of role {spec.name}")
        if not _verifier_matches(row[7], password):
            _set_password_statement(
                conn,
                sql.SQL("alter role {role} {attributes} password {verifier}"),
                role,
                attributes,
                spec.name,
                password,
            )
            changes.append(f"changed password of role {spec.name}")
        current_config = row[8]

    memberships = conn.execute(
        """
        select count(*) from pg_auth_members m
        join pg_roles r on r.oid = m.member
        where r.rolname = %s
        """,
        (spec.name,),
    ).fetchone()
    if memberships is not None and memberships[0] != 0:
        # Membership can hand a role any privilege (pg_read_all_data, redoubt_owner), and nothing
        # here creates one, so someone did it by hand. A person should look.
        raise BootstrapError(f"role {spec.name} is a member of another role; revoke that first")

    changes += _ensure_role_settings(conn, spec, current_config)
    return changes


def _ensure_role_settings(
    conn: psycopg.Connection[TupleRow], spec: RoleSpec, current_config: list[str]
) -> list[str]:
    changes: list[str] = []
    current = dict(item.split("=", 1) for item in current_config)
    role = sql.Identifier(spec.name)
    for name, value in spec.settings.items():
        if current.get(name) != value:
            conn.execute(
                sql.SQL("alter role {role} set {name} = {value}").format(
                    role=role, name=sql.Identifier(name), value=sql.Literal(value)
                )
            )
            changes.append(f"set {name} on role {spec.name}")
    for name in current.keys() - spec.settings.keys():
        conn.execute(
            sql.SQL("alter role {role} reset {name}").format(role=role, name=sql.Identifier(name))
        )
        changes.append(f"reset {name} on role {spec.name}")
    return changes


def _reset_stored_settings(conn: psycopg.Connection[TupleRow], role: str) -> list[str]:
    """What is stored for a pack's role in one database. Its migrations can store some for itself,
    and a restore that was cut off leaves one (backup.py)."""
    rows = conn.execute(
        """
        select d.datname from pg_db_role_setting s join pg_roles r on r.oid = s.setrole
        join pg_database d on d.oid = s.setdatabase where r.rolname = %s order by 1
        """,
        (role,),
    ).fetchall()
    for (database,) in rows:
        conn.execute(
            sql.SQL("alter role {} in database {} reset all").format(
                sql.Identifier(role), sql.Identifier(database)
            )
        )
    return [f"reset the settings of role {role} in database {row[0]}" for row in rows]


def _set_password_statement(
    conn: psycopg.Connection[TupleRow],
    statement: sql.SQL,
    role: sql.Identifier,
    attributes: sql.Composed,
    role_name: str,
    password: str,
) -> None:
    """Run a CREATE or ALTER ROLE that sets a password, without the password leaving this process.

    CREATE ROLE cannot take a bound parameter: Postgres has no parameters for utility statements.
    So the design's "pass it as a value" cannot be done literally. What psql's \\password does is
    the real fix, and it is what we do: libpq hashes the password here into a SCRAM verifier and
    the server only ever sees that. A verifier can still be attacked offline, so this transaction
    also turns statement logging off.
    """
    verifier = conn.pgconn.encrypt_password(
        password.encode(), role_name.encode(), b"scram-sha-256"
    ).decode()
    with conn.transaction():
        conn.execute("set local log_statement = 'none'")
        conn.execute("set local log_min_duration_statement = -1")
        conn.execute("set local log_min_error_statement = 'panic'")
        conn.execute(
            statement.format(role=role, attributes=attributes, verifier=sql.Literal(verifier))
        )


def _verifier_matches(stored: object, password: str) -> bool:
    """Does this SCRAM-SHA-256 verifier (RFC 5802) belong to this password?

    A check rather than a login attempt, so it adds no failed logins to the server log and still
    works when a read role is at its connection limit. This is what makes `.env` the source of
    truth: change a password there, run bootstrap, and the role follows.
    """
    if not isinstance(stored, str) or not stored.startswith("SCRAM-SHA-256$"):
        return False
    iterations_salt, keys = stored.removeprefix("SCRAM-SHA-256$").split("$")
    iterations, salt = iterations_salt.split(":")
    stored_key = keys.split(":")[0]
    salted = hashlib.pbkdf2_hmac(
        "sha256", password.encode(), base64.b64decode(salt), int(iterations)
    )
    client_key = hmac.digest(salted, b"Client Key", "sha256")
    return hmac.compare_digest(hashlib.sha256(client_key).digest(), base64.b64decode(stored_key))


def _ensure_database(conn: psycopg.Connection[TupleRow], database: str) -> list[str]:
    row = conn.execute(
        "select pg_get_userbyid(datdba) from pg_database where datname = %s", (database,)
    ).fetchone()
    db = sql.Identifier(database)
    owner = sql.Identifier(OWNER_ROLE)
    if row is None:
        # template0 is the pristine template: nothing anyone added to template1 comes along.
        conn.execute(
            sql.SQL("create database {db} owner {owner} template template0").format(
                db=db, owner=owner
            )
        )
        return [f"created database {database}"]
    if row[0] != OWNER_ROLE:
        # Docker Compose creates the database owned by postgres. The owner must be redoubt_owner:
        # since Postgres 15 the public schema belongs to whoever owns the database, and the harness
        # migration has to change that schema's privileges.
        conn.execute(sql.SQL("alter database {db} owner to {owner}").format(db=db, owner=owner))
        return [f"made {OWNER_ROLE} the owner of database {database}"]
    return []


def _ensure_database_privileges(
    conn: psycopg.Connection[TupleRow], database: str, runtime_roles: Sequence[str]
) -> list[str]:
    """Only our roles may connect, and none of the runtime roles may create anything.

    Postgres gives every role CONNECT and TEMPORARY on a new database through PUBLIC. A temp
    table is a writable place even for a role that can write nowhere else.
    """
    changes: list[str] = []
    db = sql.Identifier(database)

    for privilege, statement in (
        ("connect", sql.SQL("revoke connect on database {db} from public")),
        ("temporary", sql.SQL("revoke temporary on database {db} from public")),
        ("create", sql.SQL("revoke create on database {db} from public")),
    ):
        if _has_privilege(conn, "public", database, privilege):
            conn.execute(statement.format(db=db))
            changes.append(f"revoked {privilege} on {database} from public")

    for role_name in runtime_roles:
        role = sql.Identifier(role_name)
        if not _has_privilege(conn, role_name, database, "connect"):
            conn.execute(
                sql.SQL("grant connect on database {db} to {role}").format(db=db, role=role)
            )
            changes.append(f"granted connect on {database} to {role_name}")
        for privilege, statement in (
            ("temporary", sql.SQL("revoke temporary on database {db} from {role}")),
            ("create", sql.SQL("revoke create on database {db} from {role}")),
        ):
            if _has_privilege(conn, role_name, database, privilege):
                conn.execute(statement.format(db=db, role=role))
                changes.append(f"revoked {privilege} on {database} from {role_name}")
    return changes


def _ensure_function_privileges(conn: psycopg.Connection[TupleRow]) -> list[str]:
    rows = conn.execute(
        """
        select p.oid::regprocedure::text from pg_proc p
        where p.pronamespace = 'pg_catalog'::regnamespace and p.proname = any(%s)
          and has_function_privilege('public', p.oid, 'EXECUTE')
        """,
        (list(REVOKED_FUNCTIONS),),
    ).fetchall()
    changes: list[str] = []
    for (signature,) in rows:
        # The signature comes from pg_catalog itself, so it is safe to place in the statement.
        conn.execute(f"revoke execute on function {signature} from public".encode())
        changes.append(f"revoked execute on {signature} from public")
    return changes


def _ensure_language_privileges(conn: psycopg.Connection[TupleRow]) -> list[str]:
    changes: list[str] = []
    for name in TRUSTED_LANGUAGES:
        language, owner = sql.Identifier(name), sql.Identifier(OWNER_ROLE)
        if _yes(conn, "select has_language_privilege('public', %s, 'USAGE')", name):
            conn.execute(sql.SQL("revoke usage on language {} from public").format(language))
            changes.append(f"revoked use of the language {name} from public")
        if not _yes(conn, "select has_language_privilege(%s::text, %s, 'USAGE')", OWNER_ROLE, name):
            conn.execute(sql.SQL("grant usage on language {} to {}").format(language, owner))
            changes.append(f"granted use of the language {name} to {OWNER_ROLE}")
    return changes


def _ensure_pack_schemas(conn: psycopg.Connection[TupleRow], pack: PackDb) -> list[str]:
    """The pack's two schemas, its own and the one its read role sees, and who may use them."""
    changes: list[str] = []
    owner = sql.Identifier(pack.owner_role)
    # All of it or nothing: a household's tables are never left half moved.
    with conn.transaction():
        read_owner = _schema_owner(conn, pack.read_schema)
        if read_owner is None and _has_history(conn, pack.name):
            # A new, empty schema would hide that the views are somewhere else.
            raise BootstrapError(
                f"{pack.name} has data here, and its schema {pack.read_schema} is not. This"
                " database was last set up by an older version of Redoubt than this one can take"
                " over. Run `redoubt db setup` with the version before this one first"
            )
        for name in (pack.schema, pack.read_schema):
            if _schema_owner(conn, name) is None:
                conn.execute(
                    sql.SQL("create schema {} authorization {}").format(sql.Identifier(name), owner)
                )
                changes.append(f"created schema {name}")
        if read_owner == OWNER_ROLE:
            changes += _move_pack(conn, pack)
        for schema, role in ((pack.schema, APP_ROLE), (pack.read_schema, pack.read_role)):
            if not _yes(conn, "select has_schema_privilege(%s, %s, 'USAGE')", role, schema):
                conn.execute(
                    sql.SQL("grant usage on schema {} to {}").format(
                        sql.Identifier(schema), sql.Identifier(role)
                    )
                )
                changes.append(f"granted use of schema {schema} to {role}")
        opened: tuple[tuple[str, LiteralString, str, tuple[LiteralString, ...], str], ...] = (
            (pack.schema, "tables", "r", ("SELECT", "INSERT", "UPDATE", "DELETE"), APP_ROLE),
            (pack.schema, "sequences", "S", ("USAGE",), APP_ROLE),
            (pack.read_schema, "tables", "r", ("SELECT",), pack.read_role),
        )
        for schema, kind, letter, privileges, role in opened:
            rows = conn.execute(
                """
                select a.privilege_type from pg_default_acl d
                cross join lateral aclexplode(d.defaclacl) a
                where pg_get_userbyid(d.defaclrole) = %s and d.defaclnamespace = %s::regnamespace
                  and d.defaclobjtype = %s and pg_get_userbyid(a.grantee) = %s
                """,
                (pack.owner_role, schema, letter, role),
            ).fetchall()
            if {row[0] for row in rows} >= set(privileges):
                continue
            conn.execute(
                sql.SQL(
                    "alter default privileges for role {} in schema {} grant {} on {} to {}"
                ).format(
                    owner,
                    sql.Identifier(schema),
                    sql.SQL(", ").join(sql.SQL(one) for one in privileges),
                    sql.SQL(kind),
                    sql.Identifier(role),
                )
            )
            changes.append(f"new {kind} in {schema} will be open to {role}")
    return changes


def _move_pack(conn: psycopg.Connection[TupleRow], pack: PackDb) -> list[str]:
    """Before ADR 0144 a pack's tables were in `public`, owned like the harness's. Give them to the
    pack. Only their place and owner change: no row is written."""
    sets = {
        row[0]
        for row in conn.execute("select distinct migration_set from public.schema_migrations")
    } - {"harness"}
    if sets != {pack.name}:
        raise BootstrapError(
            f"the tables of {sorted(sets)} are in one place, and Redoubt can't tell which are"
            f" {pack.name}'s. A person has to move them"
        )
    # An index moves with its table, and so does the sequence of a serial or identity column.
    rows = conn.execute(
        """
        select n.nspname, c.relname, c.relkind::text from pg_class c
        join pg_namespace n on n.oid = c.relnamespace
        where c.relkind in ('r', 'p', 'v', 'm', 'f', 'S')
          and (n.nspname = %s or n.nspname = 'public' and c.relname <> all(%s))
          and not exists (
            select from pg_depend d where d.classid = 'pg_class'::regclass and d.objid = c.oid
              and d.refclassid = 'pg_class'::regclass and d.refobjsubid > 0
              and d.deptype in ('a', 'i'))
          and pg_get_userbyid(c.relowner) = %s
          and not exists (  -- the harness's own sequences
            select from pg_depend d join pg_class t on t.oid = d.refobjid
            where d.objid = c.oid and d.deptype in ('a', 'i') and t.relname = any(%s))
        order by c.oid
        """,
        (pack.read_schema, sorted(HARNESS_TABLES), OWNER_ROLE, sorted(HARNESS_TABLES)),
    ).fetchall()
    owner, home = sql.Identifier(pack.owner_role), sql.Identifier(pack.schema)
    kinds = {"v": "view", "m": "materialized view", "f": "foreign table", "S": "sequence"}
    for schema, name, kind in rows:
        what = sql.SQL(kinds.get(kind, "table"))  # pyright: ignore[reportArgumentType]
        conn.execute(
            sql.SQL("alter {} {} owner to {}").format(what, sql.Identifier(schema, name), owner)
        )
        if schema == PUBLIC_SCHEMA:
            conn.execute(
                sql.SQL("alter {} {} set schema {}").format(
                    what, sql.Identifier(schema, name), home
                )
            )
    read = sql.Identifier(pack.read_schema)
    conn.execute(sql.SQL("alter schema {} owner to {}").format(read, owner))
    conn.execute(
        sql.SQL(
            "alter default privileges for role {} in schema {} revoke select on tables from {}"
        ).format(sql.Identifier(OWNER_ROLE), read, sql.Identifier(pack.read_role))
    )
    # By name, because a table that somebody made by hand moves too.
    names = ", ".join(sorted(str(name) for _, name, _ in rows))
    return [f"gave {len(rows)} tables and views to {pack.owner_role}, and moved them: {names}"]


def app_search_path(packs: Sequence[PackDb]) -> str:
    """Where redoubt_app looks for a table named without its schema. The harness's come first, so a
    pack's table can't stand in for one."""
    return ", ".join([PUBLIC_SCHEMA, *(pack.schema for pack in packs)])


def ensure_search_path(
    conn: psycopg.Connection[TupleRow], database: str, packs: Sequence[PackDb]
) -> list[str]:
    """For this database only: the roles belong to the server, and another database on it can have
    other packs."""
    row = conn.execute(
        """
        select s.setconfig from pg_db_role_setting s join pg_roles r on r.oid = s.setrole
        join pg_database d on d.oid = s.setdatabase
        where r.rolname = %s and d.datname = current_database()
        """,
        (APP_ROLE,),
    ).fetchone()
    if row is not None and f"search_path={app_search_path(packs)}" in row[0]:
        return []
    conn.execute(
        sql.SQL("alter role {} in database {} set search_path = {}").format(
            sql.Identifier(APP_ROLE),
            sql.Identifier(database),
            sql.SQL(", ").join(
                sql.Identifier(name) for name in (PUBLIC_SCHEMA, *(p.schema for p in packs))
            ),
        )
    )
    return [f"{APP_ROLE} looks for tables in {app_search_path(packs)}"]


def _has_history(conn: psycopg.Connection[TupleRow], pack: str) -> bool:
    return _yes(conn, "select to_regclass('public.schema_migrations') is not null") and _yes(
        conn,
        "select exists (select from public.schema_migrations where migration_set = %s)",
        pack,
    )


def _schema_owner(conn: psycopg.Connection[TupleRow], schema: str) -> str | None:
    row = conn.execute(
        "select pg_get_userbyid(nspowner) from pg_namespace where nspname = %s", (schema,)
    ).fetchone()
    return None if row is None else str(row[0])


def _yes(conn: psycopg.Connection[TupleRow], query: LiteralString, *params: str) -> bool:
    row = conn.execute(query, params).fetchone()
    return row is not None and row[0] is True


def _has_privilege(
    conn: psycopg.Connection[TupleRow], role: str, database: str, privilege: str
) -> bool:
    row = conn.execute(
        "select has_database_privilege(%s, %s, %s)", (role, database, privilege)
    ).fetchone()
    return row is not None and row[0] is True
