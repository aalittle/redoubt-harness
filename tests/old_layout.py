"""A database as Redoubt left it before ADR 0144: a pack's tables in `public`, owned like the
harness's own."""

from collections.abc import Sequence

from psycopg import sql

from redoubt.db.bootstrap import OWNER_ROLE, bootstrap
from redoubt.db.migrate import load_migrations, run_migrations
from redoubt.db.packs import PackDb
from redoubt.db.settings import SUPERUSER, DbSettings

BEFORE = "create schema ask;"
AFTER = """
    grant usage on schema ask to redoubt_ask;
    grant select on all tables in schema ask to redoubt_ask;
    alter default privileges for role redoubt_owner in schema ask
      grant select on tables to redoubt_ask;
"""


def build_old(settings: DbSettings, packs: Sequence[PackDb]) -> None:
    bootstrap(settings, [])
    run_migrations(settings, [])
    with settings.connect(SUPERUSER, database="postgres", autocommit=True) as conn:
        for role in ("redoubt_app", "redoubt_ask"):
            conn.execute(
                sql.SQL("grant connect on database {} to {}").format(
                    sql.Identifier(settings.database), sql.Identifier(role)
                )
            )
    with settings.connect(OWNER_ROLE) as conn:
        for pack in packs:
            for migration in load_migrations(pack.name, pack.migrations_dir):
                first = migration.version == 1
                text = f"{BEFORE}{migration.text}{AFTER}" if first else migration.text
                conn.execute(text.encode())
                conn.execute(
                    "insert into schema_migrations (migration_set, version, file_name, sha256)"
                    " values (%s, %s, %s, %s)",
                    (
                        pack.name,
                        migration.version,
                        migration.file_name,
                        (*migration.replaces, migration.sha256)[0],
                    ),
                )


def layout(settings: DbSettings) -> dict[str, list[tuple[object, ...]]]:
    """Where everything is, whose it is, and who may do what with it."""
    users = "nspname !~ '^pg_' and nspname <> 'information_schema'"
    queries = {
        "schemas": f"select nspname, nspowner::regrole::text, nspacl::text"
        f" from pg_namespace where {users} order by 1",
        "relations": f"select nspname, relname, relkind::text, relowner::regrole::text,"
        f" (select array_agg(one::text order by one::text) from unnest(relacl) one),"
        f" reloptions::text from pg_class c join pg_namespace n on n.oid = relnamespace"
        f" where {users} order by 1, 2",
        "views": f"select nspname, relname, pg_get_viewdef(c.oid) from pg_class c"
        f" join pg_namespace n on n.oid = relnamespace where relkind = 'v' and {users}"
        f" order by 1, 2",
        "constraints": "select conrelid::regclass::text, conname, pg_get_constraintdef(oid)"
        " from pg_constraint where conrelid <> 0 order by 1, 2",
        "defaults": "select adrelid::regclass::text, adnum, pg_get_expr(adbin, adrelid)"
        " from pg_attrdef order by 1, 2",
        "new ones": "select defaclrole::regrole::text, defaclnamespace::regnamespace::text,"
        " defaclobjtype::text, defaclacl::text from pg_default_acl order by 1, 2, 3",
        "settings": "select setrole::regrole::text, setconfig::text from pg_db_role_setting"
        " join pg_database d on d.oid = setdatabase where datname = current_database()",
    }
    with settings.connect(SUPERUSER) as conn:
        conn.execute("set search_path = pg_catalog")
        return {name: conn.execute(query.encode()).fetchall() for name, query in queries.items()}
