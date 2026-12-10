"""Load the nine CSVs from Tangerine/data/ into Postgres schema raw, as tg_ingest.

    python -m tangerine.ingest.load_raw

Each table loads in ONE transaction: TRUNCATE, then COPY ... FROM STDIN streaming the file in chunks,
then one row in raw._load_log (file name, SHA-256 of the exact bytes loaded, row count). A failure
rolls that table back to its previous rows, and running the loader again gives the same rows,
never doubled. COPY uses HEADER MATCH, so a file whose columns are renamed or reordered is refused.
"""
from __future__ import annotations

import argparse
import hashlib
import sys
import time
from pathlib import Path

import psycopg
from psycopg import sql

from tangerine import config, db

DDL = config.SQL_DIR / "postgres" / "raw_tables.sql"
TABLES = list(config.EXPECTED_RAW_ROW_COUNTS)  # the nine raw tables; each loads from <table>.csv
CHUNK = 1 << 20  # 1 MiB


def _columns(cur: psycopg.Cursor, table: str) -> list[str]:
    cur.execute("select column_name from information_schema.columns where table_schema = 'raw' "
                "and table_name = %s order by ordinal_position", (table,))
    return [r[0] for r in cur.fetchall()]


def load_table(con: psycopg.Connection, table: str, path: Path) -> int:
    """Replace raw.<table> with the rows of `path` in one transaction; return the row count."""
    digest = hashlib.sha256()
    with con.transaction(), con.cursor() as cur:
        cols = _columns(cur, table)
        cur.execute(sql.SQL("truncate raw.{}").format(sql.Identifier(table)))
        copy_sql = sql.SQL("copy raw.{} ({}) from stdin with (format csv, header match)").format(
            sql.Identifier(table), sql.SQL(", ").join(map(sql.Identifier, cols)))
        with path.open("rb") as f, cur.copy(copy_sql) as copy:
            while chunk := f.read(CHUNK):
                digest.update(chunk)
                copy.write(chunk)
        rows = cur.rowcount
        cur.execute("insert into raw._load_log (table_name, file_name, file_sha256, row_count) "
                    "values (%s, %s, %s, %s)", (table, path.name, digest.hexdigest(), rows))
    return rows


def load_all(data_dir: Path = config.DATA_DIR, dsn: str | None = None,
             tables: list[str] | None = None) -> dict[str, int]:
    """Load every raw table (or just `tables`) from data_dir; return {table: rows loaded}."""
    data_dir = Path(data_dir)
    loaded: dict[str, int] = {}
    with psycopg.connect(dsn or db.dsn("ingest")) as con:
        with con.transaction():
            con.execute(DDL.read_text(encoding="utf-8"))
        for table in tables or TABLES:
            started = time.perf_counter()
            loaded[table] = load_table(con, table, data_dir / f"{table}.csv")
            print(f"  raw.{table:<16} {loaded[table]:>10,} rows  {time.perf_counter() - started:6.1f}s")
    return loaded


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--data-dir", type=Path, default=config.DATA_DIR)
    args = parser.parse_args(argv)
    print(f"Loading {args.data_dir} -> Postgres raw")
    started = time.perf_counter()
    try:
        load_all(args.data_dir)
    except (psycopg.Error, OSError, RuntimeError) as e:
        print(f"Load failed: {e}", file=sys.stderr)
        return 1
    print(f"Done in {time.perf_counter() - started:.1f}s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
