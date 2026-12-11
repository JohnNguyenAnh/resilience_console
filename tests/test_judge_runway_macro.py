"""The judge_runway dbt macro at its boundaries, in Postgres AND DuckDB, against hand-calculated answers.

The dbt macro is compiled for real (dbt compile --inline) and evaluated in Postgres; the same rows go
through DuckDB's marts.judge_runway(buffer, income, spending, one_off) with income = one_off = 0, so
buffer_left = b and gap = g. Rule (Tangerine/README.md): buffer_left <= 0 -> 0; gap <= 0 -> NULL
("no shortfall"); otherwise min(buffer_left / gap, 120) rounded to 1 decimal.
"""
import math

import pytest

from tangerine import dbt_run
from tests.pg_compare import pg_frame

pytestmark = [pytest.mark.data, pytest.mark.postgres]

# (case, buffer_left b, gap g, expected Postgres, expected DuckDB). None = NULL = "no shortfall (120+)".
CASES = [
    # buffer_left <= 0 boundary (checked first: no buffer means 0 months, whatever the gap)
    ("buffer exactly 0", 0.0, 0.01, 0.0, 0.0),
    ("buffer just above 0", 0.01, 0.01, 1.0, 1.0),
    ("buffer just below 0", -0.01, 0.01, 0.0, 0.0),
    ("buffer 0 and gap 0", 0.0, 0.0, 0.0, 0.0),
    ("buffer and gap negative", -5.0, -5.0, 0.0, 0.0),
    # gap <= 0 boundary
    ("gap exactly 0", 100.0, 0.0, None, None),
    ("gap just above 0", 100.0, 0.01, 120.0, 120.0),  # 10,000 months, capped
    ("gap just below 0", 100.0, -0.01, None, None),
    # the 120-month cap
    ("ratio exactly 120", 120.0, 1.0, 120.0, 120.0),
    ("ratio just above 120", 120.04, 1.0, 120.0, 120.0),
    ("ratio just below 120", 119.94, 1.0, 119.9, 119.9),
    ("ratio rounds up to 120", 119.96, 1.0, 120.0, 120.0),
    # rounding to 1 decimal
    ("ordinary value", 7.0, 2.0, 3.5, 3.5),
    ("exact binary half 2.25", 2.25, 1.0, 2.3, 2.3),  # 2.25 is exact in binary: both round half away from 0
    # 1.15 is stored as 1.1499999999999999. DuckDB rounds that binary value (1.1); Postgres casts to
    # numeric first, which reads it as the decimal 1.15, and rounds half away from zero (1.2).
    # A known difference of one 0.1 step (Review Focus 2), allowed by the parity rule.
    ("decimal half 1.15 (not exact in binary)", 1.15, 1.0, 1.2, 1.1),
]


@pytest.fixture(scope="module")
def macro_sql():
    return dbt_run.compile_inline("{{ judge_runway('b', 'g') }}")


@pytest.fixture(scope="module")
def results(macro_sql, con):
    values = ", ".join(f"({i}, {b!r}::float8, {g!r}::float8)" for i, (_, b, g, _, _) in enumerate(CASES))
    pg = pg_frame(f"select i, {macro_sql} as r from (values {values}) as v(i, b, g) order by i")["r"].tolist()
    pg = [None if p is None or math.isnan(p) else p for p in pg]  # pandas turns NULL in a float column into NaN
    duck = [con.execute("select marts.judge_runway(?::double, 0, ?::double, 0)", [b, g]).fetchone()[0]
            for _, b, g, _, _ in CASES]
    return {case[0]: (None if p is None else float(p), d) for case, p, d in zip(CASES, pg, duck)}


@pytest.mark.parametrize("case, b, g, want_pg, want_duck", CASES, ids=[c[0] for c in CASES])
def test_judge_runway_boundary(results, case, b, g, want_pg, want_duck):
    got_pg, got_duck = results[case]
    assert (got_pg, got_duck) == (want_pg, want_duck), (
        f"{case}: buffer_left={b}, gap={g} -> Postgres {got_pg} (want {want_pg}), DuckDB {got_duck} (want {want_duck})")


def test_backends_differ_by_at_most_one_rounding_step(results):
    for case, (pg, duck) in results.items():
        assert (pg is None) == (duck is None), case
        if pg is not None:
            assert abs(pg - duck) <= 0.1 + 1e-9, case


def test_or_cap_variant():
    sql = dbt_run.compile_inline("{{ judge_runway_or_cap('b', 'g') }}")
    got = pg_frame(f"select {sql} as r from (values (100.0::float8, 0.0::float8), (7.0, 2.0)) as v(b, g)")["r"]
    assert got.tolist() == [120.0, 3.5]  # NULL ("no shortfall") becomes the 120 cap, for statistics
