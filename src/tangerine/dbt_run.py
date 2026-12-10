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


def run(args: list[str]) -> bool:
    """Invoke dbt in-process with this project's folders; True if it succeeded."""
    from dbt.cli.main import dbtRunner  # imported here: only this command needs dbt

    export_env()
    if args and not any(a in ("--project-dir", "--profiles-dir") for a in args):
        args = [*args, "--project-dir", str(DBT_DIR), "--profiles-dir", str(DBT_DIR)]
    result = dbtRunner().invoke(args)
    return bool(result.success)


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if not args:
        print(__doc__)
        return 2
    return 0 if run(args) else 1


if __name__ == "__main__":
    sys.exit(main())
