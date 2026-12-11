"""Medians and percentiles: DuckDB median()/quantile_cont() vs Postgres percentile_cont(), on hand-made numbers.

Review Focus 1: with an even count both must AVERAGE the two middle values (not pick one). The judge numbers
I, F, S, H are medians over every month, quiet all-zero months included, so this is the whole judge parity.
Needs the running Postgres only (DuckDB runs in memory; no dataset).
"""
import duckdb
import pytest

from tests.pg_compare import pg_frame

pytestmark = pytest.mark.postgres

# (case, values, hand-calculated median, hand-calculated 25th percentile)
# Continuous percentile p over n sorted values: position p * (n - 1), interpolating linearly.
CASES = [
    ("even count: average of the middle two", [1, 2, 3, 10], 2.5, 1.75),       # (2+3)/2 ; 1 + 0.75*(2-1)
    ("odd count: the middle value", [1, 2, 10], 2.0, 1.5),                     # 2 ; 1 + 0.5*(2-1)
    ("even count with cents", [100.10, 200.20, 300.30, 400.40], 250.25, 175.175),
    ("quiet months count", [0, 0, 500, 700], 250.0, 0.0),                       # zeros stay in the median
    ("single month", [42.5], 42.5, 42.5),
]


def duckdb_stats(values):
    con = duckdb.connect()
    try:
        return con.execute("select median(x), quantile_cont(x, 0.25) from unnest(?::double[]) t(x)",
                           [values]).fetchone()
    finally:
        con.close()


def postgres_stats(values):
    row = pg_frame("select percentile_cont(0.5) within group (order by x) as m, "
                   "percentile_cont(0.25) within group (order by x) as p25 "
                   "from unnest(%s::float8[]) as t(x)", (values,))
    return float(row["m"][0]), float(row["p25"][0])


@pytest.mark.parametrize("case, values, median, p25", CASES, ids=[c[0] for c in CASES])
def test_median_and_p25_hand_calculated(case, values, median, p25):
    d_median, d_p25 = duckdb_stats(values)
    p_median, p_p25 = postgres_stats(values)
    assert (p_median, d_median) == (pytest.approx(median, abs=1e-9), pytest.approx(median, abs=1e-9)), (
        f"{case} median: Postgres {p_median}, DuckDB {d_median}, hand {median}")
    assert (p_p25, d_p25) == (pytest.approx(p25, abs=1e-9), pytest.approx(p25, abs=1e-9)), (
        f"{case} p25: Postgres {p_p25}, DuckDB {d_p25}, hand {p25}")
    assert p_median == pytest.approx(d_median, abs=1e-12) and p_p25 == pytest.approx(d_p25, abs=1e-12)


# ── The lean-month threshold at its boundary, in both engines ────────────────
# is_lean_month = money_in < lean_month_income_ratio (0.55) * the account's median money_in.
# With a median of 64, 0.55 * 64 is EXACTLY the double 35.2 (scaling by a power of two is exact), so
# "equal to the threshold" really is equal. (0.55 * 100 would be 55.00000000000001.)
LEAN = [("equal to the threshold", 35.2, False), ("just above", 35.21, False), ("just below", 35.19, True)]


@pytest.mark.parametrize("case, money_in, lean", LEAN, ids=[c[0] for c in LEAN])
def test_lean_month_boundary_both_engines(case, money_in, lean):
    months = [64.0, 64.0, 64.0, 64.0, money_in]  # median 64
    con = duckdb.connect()
    try:
        d = con.execute("select ?::double < 0.55 * median(x) from unnest(?::double[]) t(x)",
                        [money_in, months]).fetchone()[0]
    finally:
        con.close()
    p = bool(pg_frame("select %s::float8 < 0.55::float8 * percentile_cont(0.5) within group (order by x) as lean "
                      "from unnest(%s::float8[]) as t(x)", (money_in, months))["lean"][0])
    assert (p, d) == (lean, lean), f"{case}: money_in {money_in} -> Postgres {p}, DuckDB {d}, want {lean}"
