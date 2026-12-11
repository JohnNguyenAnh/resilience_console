"""Helpers to compare a Postgres table with the DuckDB reference warehouse, value by value."""
from __future__ import annotations

import datetime as dt
import math

import pandas as pd
import psycopg

from tangerine import db


def pg_frame(query: str, params=None, role: db.Role = "analyst") -> pd.DataFrame:
    """Run a query on the local Postgres and return a DataFrame (column names as Postgres gives them)."""
    with psycopg.connect(db.dsn(role)) as con, con.cursor() as cur:
        cur.execute(query, params)
        return pd.DataFrame(cur.fetchall(), columns=[c.name for c in cur.description])


def pg_count(table: str) -> int:
    return int(pg_frame(f"select count(*) as n from {table}")["n"][0])


def _normal(v):
    """One comparable form for values from either database: None for NULL/NaN, date for dates, float for numbers."""
    if v is None or v is pd.NA or v is pd.NaT or (isinstance(v, float) and math.isnan(v)):
        return None
    if isinstance(v, pd.Timestamp):
        return v.date()
    if isinstance(v, dt.datetime):
        return v.date()
    if hasattr(v, "item") and not isinstance(v, (str, bytes)):  # numpy scalars
        v = v.item()
    if isinstance(v, bool):
        return v
    if isinstance(v, (int, float)) or type(v).__name__ == "Decimal":
        return float(v)
    return v


def mismatches(duck: pd.DataFrame, pg: pd.DataFrame, keys: list[str], atol: float = 1e-6,
               limit: int = 20) -> list[str]:
    """Rows/cells that differ between two frames joined on `keys`. Empty list = identical.

    Numbers compare within atol; NULL must meet NULL; everything else must be equal.
    """
    problems = []
    if sorted(duck.columns) != sorted(pg.columns):
        return [f"columns differ: only DuckDB {sorted(set(duck.columns) - set(pg.columns))}, "
                f"only Postgres {sorted(set(pg.columns) - set(duck.columns))}"]
    d = duck.set_index(keys).sort_index()
    p = pg.set_index(keys).sort_index()
    if not d.index.equals(p.index):
        missing = d.index.difference(p.index)[:5].tolist()
        extra = p.index.difference(d.index)[:5].tolist()
        return [f"keys differ: missing in Postgres {missing}, extra in Postgres {extra}"]
    for col in d.columns:
        for key, a, b in zip(d.index, d[col], p[col]):
            a, b = _normal(a), _normal(b)
            if a is None or b is None:
                same = a is None and b is None
            elif isinstance(a, float) and isinstance(b, float) and not isinstance(a, bool):
                same = math.isclose(a, b, rel_tol=0, abs_tol=atol)  # absolute only: atol=0 is exact
            else:
                same = a == b
            if not same:
                problems.append(f"{col} @ {key}: DuckDB {a!r} != Postgres {b!r}")
                if len(problems) >= limit:
                    return problems
    return problems
