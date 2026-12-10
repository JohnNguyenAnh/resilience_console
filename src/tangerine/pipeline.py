"""Build the DuckDB warehouse from the raw CSVs.

    python -m tangerine.pipeline                   # full rebuild -> warehouse/tangerine.duckdb
    python -m tangerine.pipeline --as-of 2024-06   # point-in-time build -> warehouse/tangerine_asof_2024-06.duckdb
    python -m tangerine.pipeline --check           # only run the data-quality checks

Steps
1. Convert transactions.csv -> <warehouse dir>/transactions.parquet (once; skipped if it already exists).
2. Write the thresholds from config.py into marts.config_thresholds.
3. Run every .sql file in sql/00_raw, sql/10_staging, sql/20_marts, in filename order.
4. Record the build's cutoff in marts.build_info.
5. Run every check in sql/90_quality. Each must return 0 rows, otherwise the build fails.

Point-in-time builds: the staging layer keeps only what was known at the end of the as-of month
(months, transactions, loans and cards up to the cutoff; no loan outcomes and no standing-order
snapshot, which are end-of-data knowledge). The default build (as of the last month of data) is
unchanged by this.
"""
from __future__ import annotations

import argparse
import sys
import threading
import time
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import duckdb

from tangerine import config


@dataclass(frozen=True)
class BuildSettings:
    """Where one build writes and what it may see."""

    last_data_month: str     # the cutoff month, "YYYY-MM"
    reference_date: date     # its last day: ages and "loan still running" are measured here
    warehouse_dir: Path

    @property
    def is_full_data(self) -> bool:
        """True for the default build (as of the last month of data): loan outcomes etc. are known."""
        return self.last_data_month == config.LAST_DATA_MONTH

    @property
    def warehouse_path(self) -> Path:
        name = "tangerine.duckdb" if self.is_full_data else f"tangerine_asof_{self.last_data_month}.duckdb"
        return self.warehouse_dir / name

    @property
    def transactions_parquet(self) -> Path:
        return self.warehouse_dir / config.TRANSACTIONS_PARQUET.name


def build_settings(as_of: str | None = None, warehouse_dir: Path | None = None) -> BuildSettings:
    month, reference = config.as_of_settings(as_of)
    return BuildSettings(month, reference, Path(warehouse_dir) if warehouse_dir else config.WAREHOUSE_DIR)


def connect(read_only: bool = False, path: Path | None = None) -> duckdb.DuckDBPyConnection:
    """Open a warehouse file (default: the main warehouse, config.WAREHOUSE_PATH)."""
    path = Path(path) if path else config.WAREHOUSE_PATH
    if read_only and not path.exists():
        raise FileNotFoundError(f"{path} does not exist yet. Build it first: python -m tangerine.pipeline")
    path.parent.mkdir(parents=True, exist_ok=True)
    return duckdb.connect(str(path), read_only=read_only)


def render_sql(text: str, settings: BuildSettings | None = None) -> str:
    """Fill the placeholders in the SQL files: paths and the build's cutoff."""
    s = settings or build_settings()
    return (
        text.replace("{{DATA_DIR}}", config.DATA_DIR.as_posix())
        .replace("{{TRANSACTIONS_PARQUET}}", s.transactions_parquet.as_posix())
        .replace("{{REFERENCE_DATE}}", s.reference_date.isoformat())
        .replace("{{LAST_DATA_MONTH}}", s.last_data_month)
        .replace("{{IS_FULL_DATA}}", "true" if s.is_full_data else "false")
    )


def sql_files(folder: str) -> list[Path]:
    return sorted((config.SQL_DIR / folder).glob("*.sql"))


def convert_transactions_to_parquet(con: duckdb.DuckDBPyConnection, target: Path) -> None:
    """transactions.csv is ~100 MB; Parquet is ~5x smaller and much faster to query. All rows: staging cuts them."""
    if target.exists():
        print(f"  transactions parquet already exists: {target.name}")
        return
    source = config.DATA_DIR / "transactions.csv"
    if not source.exists():
        raise FileNotFoundError(
            f"{source} is missing. Copy the datathon pack's transactions.csv into {config.DATA_DIR}."
        )
    con.execute(
        f"""
        copy (
            select * from read_csv('{source.as_posix()}', header = true,
                types = {{'date': 'DATE', 'partner_bank': 'VARCHAR', 'partner_account': 'VARCHAR',
                          'purpose': 'VARCHAR'}})
        ) to '{target.as_posix()}' (format parquet, compression zstd)
        """
    )
    print(f"  wrote {target.name} ({target.stat().st_size / 1e6:.1f} MB)")


def write_thresholds(con: duckdb.DuckDBPyConnection) -> None:
    con.execute("create schema if not exists marts")
    con.execute(
        "create or replace table marts.config_thresholds "
        "(threshold_name varchar primary key, threshold_value double, meaning varchar)"
    )
    con.executemany(
        "insert into marts.config_thresholds values (?, ?, ?)",
        [(name, float(value), meaning) for name, (value, meaning) in config.THRESHOLDS.items()],
    )
    con.execute("comment on table marts.config_thresholds is "
                "'Every threshold our flags and plans use, copied from src/tangerine/config.py so SQL and Python agree.'")
    con.execute("comment on column marts.config_thresholds.threshold_name is 'Name used in config.THRESHOLDS.'")
    con.execute("comment on column marts.config_thresholds.threshold_value is 'The value.'")
    con.execute("comment on column marts.config_thresholds.meaning is 'What the threshold controls, in plain English.'")


def run_sql_folders(con: duckdb.DuckDBPyConnection, settings: BuildSettings) -> None:
    for folder in config.SQL_BUILD_FOLDERS:
        print(f"[{folder}]")
        for path in sql_files(folder):
            started = time.perf_counter()
            con.execute(render_sql(path.read_text(encoding="utf-8"), settings))
            print(f"  {path.name:<45} {time.perf_counter() - started:5.2f}s")


def write_build_info(con: duckdb.DuckDBPyConnection, settings: BuildSettings) -> None:
    con.execute("create or replace table marts.build_info as "
                "select ?::varchar as as_of_month, current_timestamp::timestamp as built_at",
                [settings.last_data_month])
    con.execute("comment on table marts.build_info is 'One row: the cutoff this warehouse was built as of.'")
    con.execute("comment on column marts.build_info.as_of_month is 'Last month of data this build may see, YYYY-MM.'")
    con.execute("comment on column marts.build_info.built_at is 'When the build ran.'")


def run_quality_checks(con: duckdb.DuckDBPyConnection, settings: BuildSettings | None = None) -> dict[str, int]:
    """Return {check file name: number of violating rows}. Pass = every value is 0."""
    results = {}
    for path in sql_files(config.SQL_QUALITY_FOLDER):
        rows = con.execute(render_sql(path.read_text(encoding="utf-8"), settings)).fetchall()
        results[path.name] = len(rows)
    return results


def print_quality(results: dict[str, int]) -> bool:
    print(f"[{config.SQL_QUALITY_FOLDER}]")
    for name, n_bad in results.items():
        print(f"  {'PASS' if n_bad == 0 else 'FAIL'}  {name}" + ("" if n_bad == 0 else f"  ({n_bad} bad rows)"))
    return all(n == 0 for n in results.values())


def first_data_month(data_dir: Path | None = None) -> str:
    """Earliest month in monthly_summary.csv, read straight from the CSV (no warehouse needed)."""
    path = Path(data_dir or config.DATA_DIR) / "monthly_summary.csv"
    con = duckdb.connect()
    try:
        return con.execute(f"select min(month) from read_csv('{path.as_posix()}', all_varchar = true)").fetchone()[0]
    finally:
        con.close()


def build(as_of: str | None = None, warehouse_dir: Path | None = None) -> Path:
    """Build the warehouse as of a month (default: all data) and return its path. Raises if a quality check fails.

    Writes tangerine.duckdb for the default build, tangerine_asof_<YYYY-MM>.duckdb otherwise.
    """
    settings = build_settings(as_of, warehouse_dir)
    first = first_data_month()
    if settings.last_data_month < first:
        raise ValueError(f'invalid --as-of "{settings.last_data_month}": before the first month of data ({first})')
    started = time.perf_counter()
    print(f"Raw data : {config.DATA_DIR}")
    print(f"Warehouse: {settings.warehouse_path} (as of {settings.last_data_month})")
    con = connect(path=settings.warehouse_path)
    try:
        convert_transactions_to_parquet(con, settings.transactions_parquet)
        write_thresholds(con)
        run_sql_folders(con, settings)
        write_build_info(con, settings)
        ok = print_quality(run_quality_checks(con, settings))
    finally:
        con.close()
    print(f"Done in {time.perf_counter() - started:.1f}s - quality checks {'PASSED' if ok else 'FAILED'}")
    if not ok:
        raise RuntimeError(f"Warehouse build failed quality checks: {settings.warehouse_path}")
    return settings.warehouse_path


_BUILD_LOCK = threading.Lock()


def ensure_warehouse() -> None:
    """Build the warehouse if it's missing (a fresh git clone has only the raw CSVs). Safe to call at startup."""
    with _BUILD_LOCK:
        if not config.WAREHOUSE_PATH.exists():
            print(f"Warehouse not found - building it from {config.DATA_DIR} (one time, ~15 s)...")
            build()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--check", action="store_true", help="only run the data-quality checks")
    parser.add_argument("--as-of", metavar="YYYY-MM", help="point-in-time build: only data known at the end of this month")
    args = parser.parse_args(argv)
    try:
        if args.check:
            settings = build_settings(args.as_of)
            con = connect(read_only=True, path=settings.warehouse_path)
            ok = print_quality(run_quality_checks(con, settings))
            con.close()
            return 0 if ok else 1
        build(args.as_of)
    except (ValueError, RuntimeError) as e:  # bad --as-of, or failed quality checks: a message, not a traceback
        print(e, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
