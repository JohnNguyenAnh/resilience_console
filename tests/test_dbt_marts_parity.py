"""dbt marts in Postgres must equal the DuckDB reference marts, and the judge numbers must match the oracle.

Needs the CSVs, the DuckDB warehouse, the running Postgres, and a dbt build:
    python -m tangerine.ingest.load_raw && python -m tangerine.dbt_run seed && python -m tangerine.dbt_run build
Every comparison here is on EVERY row, not a sample.
"""
import math

import pandas as pd
import pytest

from tests.pg_compare import mismatches, pg_frame

pytestmark = [pytest.mark.data, pytest.mark.postgres]


def duck(con, sql):
    return con.execute(sql).df()


def column_types(schema: str, table: str) -> dict[str, str]:
    rows = pg_frame("select column_name, data_type from information_schema.columns "
                    "where table_schema = %s and table_name = %s", (schema, table))
    return dict(zip(rows["column_name"], rows["data_type"]))


# ── Seed ─────────────────────────────────────────────────────────────────────
def test_thresholds_seed_matches_duckdb(con):
    problems = mismatches(duck(con, "select * from marts.config_thresholds"),
                          pg_frame("select * from marts.config_thresholds"), ["threshold_name"], atol=0)
    assert not problems, "\n".join(problems)


def test_thresholds_seed_types_are_declared():
    assert column_types("marts", "config_thresholds") == {
        "threshold_name": "text", "threshold_value": "double precision", "meaning": "text"}


# ── Marts: every row, every column vs DuckDB ─────────────────────────────────
# table -> key columns. Each mart is added here in the commit that ports it.
MART_KEYS = {
    "dim_district": ["district_id"],
    "dim_account": ["account_id"],
    "fact_account_month": ["account_id", "month"],  # all 185,326 rows
    "mart_customer_profile": ["account_id"],         # all 4,500 accounts, every column within 1e-6
}


@pytest.mark.parametrize("table", list(MART_KEYS))
def test_mart_matches_duckdb_every_row(con, table):
    keys = MART_KEYS[table]
    want = duck(con, f"select * from marts.{table}")
    got = pg_frame(f"select * from marts.{table}")
    assert len(got) == len(want), f"{table}: Postgres {len(got)} rows, DuckDB {len(want)}"
    problems = mismatches(want, got, keys)
    assert not problems, f"{table}:\n" + "\n".join(problems)


@pytest.mark.parametrize("table", [*MART_KEYS, "mart_shock_runways"])
def test_mart_docs_persisted(con, table):
    """Table and column descriptions reach Postgres (persist_docs), the same text as DuckDB's comments."""
    want = dict(con.execute("select column_name, comment from duckdb_columns() "
                            "where schema_name = 'marts' and table_name = ?", [table]).fetchall())
    got = pg_frame("select a.attname as column_name, col_description(a.attrelid, a.attnum) as comment "
                   "from pg_attribute a where a.attrelid = %s::regclass and a.attnum > 0 and not a.attisdropped",
                   (f"marts.{table}",))
    assert dict(zip(got["column_name"], got["comment"])) == want
    table_comment = pg_frame("select obj_description(%s::regclass, 'pg_class') as c", (f"marts.{table}",))["c"][0]
    assert table_comment == con.execute("select comment from duckdb_tables() where schema_name = 'marts' "
                                        "and table_name = ?", [table]).fetchone()[0]


# ── Judge numbers: Postgres vs the independent oracle ───────────────────────
JUDGE_COLUMNS = ["typical_income", "typical_fixed_costs", "typical_spending",
                 "typical_household_bills", "buffer", "running_loan_payment"]


def test_profile_parity_postgres(data_dir):
    """I, F, S, H, B, P from the Postgres mart equal tangerine.judge_reference within 0.01, for all 4,500."""
    from tangerine import judge_reference

    oracle = judge_reference.judge_numbers(data_dir).sort_index()
    got = pg_frame("select * from marts.mart_customer_profile").set_index("account_id").sort_index()
    assert len(got) == 4500 and got.index.equals(oracle.index)
    for column in JUDGE_COLUMNS:
        diff = (got[column].astype(float) - oracle[column]).abs()
        worst = diff.idxmax()
        assert diff.max() < 0.01, (f"{column}: worst account {worst} Postgres={got.at[worst, column]} "
                                   f"oracle={oracle.at[worst, column]}")


def test_even_month_median(con):
    """Review Focus 1: on an even month count the median is the mean of the two middle months. For 20 such
    accounts, Postgres percentile_cont(0.5) gives the same I as DuckDB median() within 1e-9."""
    want = duck(con, "select account_id, typical_income from marts.mart_customer_profile "
                     "where months_of_history % 2 = 0 order by account_id limit 20").set_index("account_id")
    assert len(want) == 20
    got = pg_frame("select account_id, typical_income from marts.mart_customer_profile "
                   "where account_id = any(%s)", (want.index.tolist(),)).set_index("account_id")
    for account in want.index:
        a, b = want.at[account, "typical_income"], float(got.at[account, "typical_income"])
        assert abs(a - b) < 1e-9, f"account {account}: DuckDB {a!r} Postgres {b!r}"


# ── Shock runways: the judge_runway macro on every account ───────────────────
RUNWAY_COLUMNS = ["runway_no_shock", "runway_job_loss_ei55", "runway_bills_up_15", "runway_furnace_1_month",
                  "runway_job_loss_plus_bills", "stress_runway_no_shock", "stress_runway_job_loss_ei55"]
ORACLE_TWISTS = {"no_shock": "runway_no_shock", "job_loss_ei55": "runway_job_loss_ei55",
                 "bills_up_15": "runway_bills_up_15", "furnace_1_month": "runway_furnace_1_month",
                 "job_loss_plus_bills": "runway_job_loss_plus_bills"}


def runway_differences(want, got, columns):
    """Compare two runway frames (index account_id) column by column.

    Returns {column: (null_pattern_mismatches, [(account, want, got), ...] for every differing value)}.
    """
    out = {}
    for column in columns:
        a, b = want[column].astype(float), got[column].astype(float)
        null_bad = list(a.index[a.isna() != b.isna()])
        both = a.notna() & b.notna()
        diff = [(acc, a[acc], b[acc]) for acc in a.index[both & (a != b)]]
        out[column] = (null_bad, diff)
    return out


RUNWAY_INPUTS = ["buffer", "typical_income", "typical_spending", "typical_household_bills", "lean_month_income_p25"]


def unrounded_runways(profile):
    """buffer_left / gap before rounding, per account and runway column (the same inputs as the mart)."""
    b, i, s = profile["buffer"], profile["typical_income"], profile["typical_spending"]
    h, il = profile["typical_household_bills"], profile["lean_month_income_p25"]
    inputs = {
        "runway_no_shock": (b, s - i),
        "runway_job_loss_ei55": (b, s - 0.55 * i),
        "runway_bills_up_15": (b, (s + 0.15 * h) - i),
        "runway_furnace_1_month": (b - s, s - i),
        "runway_job_loss_plus_bills": (b, (s + 0.15 * h) - 0.55 * i),
        "stress_runway_no_shock": (b, s - il),
        "stress_runway_job_loss_ei55": (b, s - 0.55 * il),
    }
    return pd.DataFrame({column: left / gap for column, (left, gap) in inputs.items()})


def on_rounding_edge(ratio: float) -> bool:
    """True if ratio * 10 sits on a .5 (within float noise): where the two engines may round one step apart."""
    x = ratio * 10
    return abs(x - math.floor(x) - 0.5) < 1e-9


def assert_runways_close(differences, total, unrounded):
    """Null pattern exact; >= 99.9% identical; every other value must be exactly one 0.1 step away AND its
    unrounded value must sit on a .x5 rounding edge (the only known engine difference). Prints every difference."""
    for column, (null_bad, diff) in differences.items():
        assert not null_bad, f"{column}: no-shortfall (NULL) pattern differs for accounts {null_bad[:20]}"
        for account, a, b in diff:
            ratio = float(unrounded.at[account, column])
            print(f"{column}: account {account} reference {a} Postgres {b} unrounded {ratio!r}")
            assert abs(abs(a - b) - 0.1) < 1e-9 and on_rounding_edge(ratio), (
                f"{column}: account {account} reference {a} Postgres {b}: unrounded {ratio!r} "
                "is not a .x5 rounding edge, so this is not the known rounding difference")
        assert len(diff) / total <= 0.001, f"{column}: {len(diff)} of {total} differ (more than 0.1%)"


def test_tolerance_accepts_a_rounding_edge_difference():
    """1.15 is stored as 1.1499999999999999: DuckDB rounds to 1.1, Postgres to 1.2. That is the one allowed cause."""
    unrounded = pd.DataFrame({"runway_no_shock": [1.15]}, index=[1])
    assert_runways_close({"runway_no_shock": ([], [(1, 1.1, 1.2)])}, 10_000, unrounded)


def test_tolerance_rejects_an_unexplained_difference():
    """A 0.1 difference on a value that is NOT on a .x5 edge (1.13) is a port bug, even though it is small."""
    unrounded = pd.DataFrame({"runway_no_shock": [1.13]}, index=[1])
    with pytest.raises(AssertionError, match="not a .x5 rounding edge"):
        assert_runways_close({"runway_no_shock": ([], [(1, 1.1, 1.2)])}, 10_000, unrounded)


def test_shock_runways_vs_duckdb(con):
    """Review Focus 2: all 4,500 accounts x 7 runway columns, Postgres vs the DuckDB mart."""
    want = duck(con, "select * from marts.mart_shock_runways").set_index("account_id").sort_index()
    got = pg_frame("select * from marts.mart_shock_runways").set_index("account_id").sort_index()
    assert sorted(got.columns) == sorted(want.columns) and got.index.equals(want.index) and len(got) == 4500
    unrounded = unrounded_runways(pg_frame(f"select account_id, {', '.join(RUNWAY_INPUTS)} "
                                           "from marts.mart_customer_profile").set_index("account_id").astype(float))
    assert_runways_close(runway_differences(want, got, RUNWAY_COLUMNS), len(want), unrounded)


def test_shock_runways_vs_oracle(data_dir):
    """The five judge twists in Postgres vs tangerine.judge_reference, on every account."""
    from tangerine import judge_reference

    ref = judge_reference.twist_runways(data_dir).sort_index().rename(columns=ORACLE_TWISTS)
    got = pg_frame("select * from marts.mart_shock_runways").set_index("account_id").sort_index()
    assert got.index.equals(ref.index)
    # The oracle's own I, S, H, B; it has no lean-month income, which only the stress columns (not compared) use.
    oracle_inputs = judge_reference.judge_numbers(data_dir).assign(lean_month_income_p25=float("nan"))
    unrounded = unrounded_runways(oracle_inputs)
    assert_runways_close(runway_differences(ref, got, list(ORACLE_TWISTS.values())), len(ref), unrounded)


# ── dbt unit tests (hand-made rows, boundary cases) ──────────────────────────
def test_dbt_unit_tests_pass():
    """Runs every dbt unit test (dbt/models/marts/_unit_tests.yml); dbt prints expected vs actual on failure."""
    from tangerine import dbt_run

    assert dbt_run.run(["test", "--select", "test_type:unit"]), "a dbt unit test failed: see the dbt output above"
