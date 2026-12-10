"""Connection strings for the local Postgres, one per least-privilege login.

    dsn("app")  ->  "host='localhost' port='5433' dbname='tangerine' user='tg_app' password='...'"

Values come from environment variables, falling back to the project's .env file (gitignored):
TG_PG_HOST, TG_PG_PORT, TG_PG_DB and TG_PG_<ROLE>_PASSWORD. No database library is imported
here, so importing this module never pulls a driver into the engine.
"""
from __future__ import annotations

import os
from functools import lru_cache
from typing import Literal

from tangerine import config

Role = Literal["ingest", "transform", "app", "analyst"]
ROLES: tuple[Role, ...] = ("ingest", "transform", "app", "analyst")
ENV_FILE = config.PROJECT_ROOT / ".env"


@lru_cache(maxsize=1)
def _env_file() -> dict[str, str]:
    """KEY=VALUE lines of .env (comments and blank lines skipped). A missing file is empty."""
    if not ENV_FILE.exists():
        return {}
    values = {}
    for line in ENV_FILE.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            values[key.strip()] = value.strip()
    return values


def setting(name: str, default: str | None = None) -> str:
    """An environment variable, else its value in .env, else `default`; raises if none is set."""
    value = os.environ.get(name) or _env_file().get(name) or default
    if not value:
        raise RuntimeError(f"{name} is not set: add it to .env (see .env.example)")
    return value


def _quote(value: str) -> str:
    """libpq keyword/value quoting: wrap in single quotes, escape backslashes and quotes."""
    return "'" + value.replace("\\", "\\\\").replace("'", "\\'") + "'"


def dsn(role: Role) -> str:
    """libpq connection string for the login user of `role` (tg_<role>)."""
    if role not in ROLES:
        raise ValueError(f"role must be one of {ROLES}, got {role!r}")
    parts = {
        "host": setting("TG_PG_HOST", "localhost"),
        "port": setting("TG_PG_PORT", "5432"),
        "dbname": setting("TG_PG_DB", "tangerine"),
        "user": f"tg_{role}",
        "password": setting(f"TG_PG_{role.upper()}_PASSWORD"),
    }
    return " ".join(f"{k}={_quote(v)}" for k, v in parts.items())
