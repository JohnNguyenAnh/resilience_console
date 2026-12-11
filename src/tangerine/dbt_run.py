"""Run dbt on the project in dbt/, with the Postgres settings from .env.

    python -m tangerine.dbt_run build --select staging
    python -m tangerine.dbt_run docs generate

dbt reads connection settings only from environment variables (dbt/profiles.yml); this fills any
that are missing from .env (gitignored), so no secret is ever typed on the command line.
"""
from __future__ import annotations

import os
import sys

from tangerine import config, db

DBT_DIR = config.PROJECT_ROOT / "dbt"


def export_env() -> None:
    """Copy .env values into os.environ, without overriding variables that are already set."""
    for key, value in db._env_file().items():
        os.environ.setdefault(key, value)


def use_utf8_console() -> None:
    """Print dbt's output as UTF-8. A failing unit test's diff marks changed cells with an arrow that the
    Windows console code page (cp1252) cannot encode, so dbt's logger printed a Python traceback around it.

    PYTHONIOENCODING is read only when Python starts, so it covers child processes; dbt runs in THIS process,
    so stdout and stderr are also switched in place.
    """
    os.environ["PYTHONIOENCODING"] = "utf-8"
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")


def run(args: list[str]) -> bool:
    """Invoke dbt in-process with this project's folders; True if it succeeded."""
    from dbt.cli.main import dbtRunner  # imported here: only this command needs dbt

    export_env()
    use_utf8_console()
    if args and not any(a in ("--project-dir", "--profiles-dir") for a in args):
        args = [*args, "--project-dir", str(DBT_DIR), "--profiles-dir", str(DBT_DIR)]
    result = dbtRunner().invoke(args)
    return bool(result.success)


def compile_inline(sql: str) -> str:
    """Compile a snippet of dbt SQL (e.g. a macro call) to plain SQL, without running it."""
    from dbt.cli.main import dbtRunner

    export_env()
    result = dbtRunner().invoke(["--quiet", "compile", "--inline", sql,
                                 "--project-dir", str(DBT_DIR), "--profiles-dir", str(DBT_DIR)])
    if not result.success:
        raise RuntimeError(f"dbt compile failed: {result.exception}")
    return result.result.results[0].node.compiled_code.strip()


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if not args:
        print(__doc__)
        return 2
    return 0 if run(args) else 1


if __name__ == "__main__":
    sys.exit(main())
