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
                names.add("tangerine." + (node.module or ""))
            else:
                names.add(node.module or "")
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
