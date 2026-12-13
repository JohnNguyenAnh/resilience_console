"""Build the one ProfileRepository the app, the CLI and the tests read through.

    get_repository()            -> TANGERINE_BACKEND (environment, then .env), else DuckDB
    get_repository("postgres")  -> an explicit choice wins

Each backend's database code is imported only when that backend is built, so choosing DuckDB never loads the
Postgres driver and the engine never imports either (tests/test_imports.py).
"""
from __future__ import annotations

from tangerine import config, db
from tangerine.repository import ProfileRepository

POSTGRES_HELP = ("Start it with `docker compose up -d postgres`, load and build it with "
                 "`python -m tangerine.ingest.load_raw` then `python -m tangerine.dbt_run seed` and "
                 "`python -m tangerine.dbt_run build`, or use the default backend (TANGERINE_BACKEND=duckdb).")


def backend_name(backend: str | None = None) -> str:
    """The backend to use: the argument, else the TANGERINE_BACKEND setting, else DuckDB."""
    name = (backend or db.setting(config.BACKEND_SETTING, config.DEFAULT_BACKEND)).strip().lower()
    if name not in config.BACKENDS:
        raise ValueError(f"{config.BACKEND_SETTING} must be one of {', '.join(config.BACKENDS)}, got {name!r}")
    return name


def get_repository(backend: str | None = None) -> ProfileRepository:
    """The repository for the chosen backend, fully loaded (DuckDB builds its warehouse first if missing)."""
    if backend_name(backend) == "postgres":
        import psycopg

        from tangerine.repositories.postgres_repo import PostgresRepository

        try:
            return PostgresRepository(db.dsn("app"))
        except psycopg.Error as e:  # no server, wrong port, marts not built yet, ...
            reason = str(e).strip().splitlines()[0] if str(e).strip() else type(e).__name__
            raise RuntimeError(f"Cannot read the Postgres warehouse as tg_app ({reason}). {POSTGRES_HELP}") from None

    from tangerine import pipeline
    from tangerine.repositories.duckdb_repo import DuckDBRepository

    pipeline.ensure_warehouse()
    return DuckDBRepository(config.WAREHOUSE_PATH)
