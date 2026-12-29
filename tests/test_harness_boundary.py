"""Import rules between the harness and domain packs.

1. The harness never imports a pack.
2. A pack never imports another pack.
3. A pack imports only the harness's public interface, `redoubt.app`, and the harness never does.
4. A pack has no SQL of its own on the harness's tables. Its migrations may only point at them.

See docs/architecture.md ("The import rule") and docs/adr/0005-agents-over-domain-packs.md.
For rule 3, docs/adr/0100-one-public-interface-for-apps.md. For rule 4, docs/adr/0103-no-app-sql.md.
"""

import ast
import re
from collections.abc import Iterator
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
HARNESS_ROOT = REPO_ROOT / "src" / "redoubt"
PACKS_ROOT = REPO_ROOT / "examples"


def pack_names() -> set[str]:
    """Every directory under examples/ with an __init__.py is a pack."""
    return {p.parent.name for p in PACKS_ROOT.glob("*/__init__.py")}


def imported_top_level_names(source: str) -> set[str]:
    """Return the first part of every absolute module name imported in `source`."""
    names: set[str] = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            names.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            names.add(node.module.split(".")[0])
    return names


def harness_modules(source: str) -> set[str]:
    """Every module of the harness that `source` imports, by its full name.

    `from redoubt import x` counts as `redoubt.x`, because x can be a module.
    """
    names: set[str] = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            if node.module == "redoubt":
                names.update(f"redoubt.{alias.name}" for alias in node.names)
            else:
                names.add(node.module)
    return {name for name in names if name.split(".")[0] == "redoubt"}


def is_public(module: str) -> bool:
    return module == "redoubt.app" or module.startswith("redoubt.app.")


def offenders(root: Path, forbidden: set[str]) -> list[str]:
    return [
        f"{path.relative_to(REPO_ROOT)} imports {sorted(hits)}"
        for path in sorted(root.rglob("*.py"))
        if (hits := imported_top_level_names(path.read_text()) & forbidden)
    ]


def test_harness_does_not_import_any_pack() -> None:
    assert list(HARNESS_ROOT.rglob("*.py")), f"no Python files under {HARNESS_ROOT}"
    found = offenders(HARNESS_ROOT, pack_names() | {"examples"})
    assert not found, "harness imports a pack:\n" + "\n".join(found)


def test_packs_do_not_import_each_other() -> None:
    packs = pack_names()
    found = [
        line for pack in sorted(packs) for line in offenders(PACKS_ROOT / pack, packs - {pack})
    ]
    assert not found, "a pack imports another pack:\n" + "\n".join(found)


def test_checker_catches_forbidden_imports() -> None:
    # Guards against the tests above passing for the wrong reason (e.g. a parsing bug).
    assert "household_finance" in imported_top_level_names("from household_finance import x")
    assert "examples" in imported_top_level_names("import examples.household_finance")
    assert imported_top_level_names("from . import loop") == set()


def test_packs_import_only_the_public_interface() -> None:
    found = [
        f"{path.relative_to(REPO_ROOT)} imports {sorted(private)}"
        for path in sorted(PACKS_ROOT.rglob("*.py"))
        if (private := {m for m in harness_modules(path.read_text()) if not is_public(m)})
    ]
    assert not found, "a pack imports what is private to the harness:\n" + "\n".join(found)


def test_the_harness_does_not_use_its_own_public_interface() -> None:
    """It only passes names on, so a use of it inside would sooner or later be a circle."""
    public = HARNESS_ROOT / "app"
    found = [
        str(path.relative_to(REPO_ROOT))
        for path in sorted(HARNESS_ROOT.rglob("*.py"))
        if not path.is_relative_to(public)
        and any(is_public(m) for m in harness_modules(path.read_text()))
    ]
    assert not found


def test_checker_catches_private_imports() -> None:
    private = ("import redoubt", "import redoubt.ask as a", "from redoubt import ask")
    for source in (*private, "def f():\n    from redoubt.trace import Notice"):
        assert not all(map(is_public, harness_modules(source))), source
    for source in ("from redoubt.app import Tool", "from redoubt.app.screens import Fact"):
        assert harness_modules(source) and all(map(is_public, harness_modules(source))), source
    assert harness_modules("from redoubt_other import x") == set()


def harness_tables() -> set[str]:
    migrations = sorted((HARNESS_ROOT / "db" / "migrations").glob("*.sql"))
    return set(
        re.findall(r"(?im)^create table (\w+)", "\n".join(m.read_text() for m in migrations))
    )


def texts(source: str) -> Iterator[str]:
    """Every string in the code, with neighbours joined as Python joins them. Not the docstrings:
    "from session" can be a sentence there."""
    tree = ast.parse(source)
    # A string that stands by itself does nothing: it is a docstring or a note.
    skip = {id(node.value) for node in ast.walk(tree) if isinstance(node, ast.Expr)}
    for node in ast.walk(tree):
        if isinstance(node, ast.JoinedStr):
            skip |= {id(part) for part in node.values}  # not the strings inside its braces
    for node in ast.walk(tree):
        if id(node) in skip:
            continue
        if isinstance(node, ast.JoinedStr):
            parts = (p.value if isinstance(p, ast.Constant) else " {} " for p in node.values)
            yield "".join(map(str, parts))
        elif isinstance(node, ast.Constant) and isinstance(node.value, str):
            yield node.value
        elif isinstance(node, ast.Constant) and isinstance(node.value, bytes):
            yield node.value.decode(errors="replace")


def tables_used(sql: str, tables: set[str]) -> set[str]:
    named = "|".join(sorted(tables))
    before = r'\b(?:from|join|into|update|using|table|only|truncate)\s+(?:public\.)?"?'
    listed = r"\bfrom\s+[\w\s.,]*,\s*"  # from txn t, write_log w
    return {
        table.lower()
        for start in (before, listed)
        for table in re.findall(rf"(?i){start}({named})\b", sql)
    }


def test_packs_have_no_sql_on_the_harness_tables() -> None:
    tables = harness_tables()
    assert {"household", "proposal", "write_log", "import_batch"} <= tables
    found: list[str] = []
    for path in sorted(PACKS_ROOT.rglob("*.py")):
        for text in texts(path.read_text()):
            found += [f"{path.relative_to(REPO_ROOT)}: {t}" for t in tables_used(text, tables)]
    for path in sorted(PACKS_ROOT.rglob("*.sql")):
        code = re.sub(r"--.*", "", path.read_text())
        found += [f"{path.relative_to(REPO_ROOT)}: {t}" for t in tables_used(code, tables)]
    assert not found, "a pack reads or writes the harness's tables:\n" + "\n".join(found)


def test_checker_catches_sql_on_the_harness_tables() -> None:
    tables = {"proposal", "write_log"}
    for source in (
        "x = 'select 1 from proposal p'",
        "x = b'insert into write_log (id) values (1)'",
        "x = ('select 1 from txn t' ' join write_log w on true')",
        "x = 'select 1 from txn t, write_log w'",
        "x = 'truncate write_log'",
        "x = f'select 1 {\"where exists (select 1 from write_log)\" if y else z}'",
        "x = f'update proposal set {y} = 1'",
        "x = f'select {y} from ' f'public.write_log'",
    ):
        assert any(tables_used(text, tables) for text in texts(source)), source
    for source in ('"""Take it from proposal to approval."""', "x = 'select 1 from proposals'"):
        assert not any(tables_used(text, tables) for text in texts(source)), source
