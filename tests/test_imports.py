"""Architecture guards: who may import what. Parsed with `ast`, so nothing is executed."""
import ast
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parents[1] / "src" / "tangerine"


def imported_modules(path: Path) -> set[str]:
    """Every module named in an `import` or `from ... import` anywhere in the file (incl. inside functions)."""
    names = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            if node.level:  # relative import (from . import x) = inside the tangerine package
                module = "tangerine" + ("." + node.module if node.module else "")
            else:
                module = node.module or ""
            names.add(module)
            # `from pkg import sub` may import the submodule pkg.sub, so record that too.
            names.update(f"{module}.{alias.name}" for alias in node.names)
    return names


def test_oracle_imports_nothing_from_tangerine():
    """The judge oracle must not share code with what it checks, or a shared bug passes parity."""
    bad = {m for m in imported_modules(SRC / "judge_reference.py")
           if m == "tangerine" or m.startswith("tangerine.")}
    assert bad == set()


DB_MODULES = {"duckdb", "sqlalchemy", "psycopg", "psycopg2", "tangerine.pipeline", "tangerine.repositories"}


@pytest.mark.parametrize("module", ["engine.py", "check_engine.py", "history.py", "repository.py"])
def test_engine_has_no_db_imports(module):
    """The engine gets its data through a ProfileRepository; it never opens a database itself."""
    bad = {m for m in imported_modules(SRC / module)
           if any(m == db or m.startswith(db + ".") for db in DB_MODULES)}
    assert bad == set()


def test_guard_sees_from_package_import_submodule(tmp_path):
    """`from tangerine import pipeline` must count as importing tangerine.pipeline (the old engine's form)."""
    f = tmp_path / "x.py"
    f.write_text("from tangerine import pipeline\nfrom tangerine import repositories as r\nfrom . import config\n",
                 encoding="utf-8")
    assert {"tangerine.pipeline", "tangerine.repositories", "tangerine.config"} <= imported_modules(f)
