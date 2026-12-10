"""Point-in-time ("as of") warehouse builds must not see the future, and the default build must not change.

An as-of build keeps only what was known at the end of its cutoff month: no later months or
transactions, no loans or cards that start later, no loan outcomes (status / defaulted) and no
standing-order snapshot (both are end-of-data knowledge). Builds go to pytest's tmp folders, never git.

Cutoff used here: 2024-06. (All accounts were opened by 2024-12, so 2024-06 is a cutoff with accounts
that do not exist yet, which Review Focus 4 needs; 2025-06 has none.)
"""
import numpy as np
import pandas as pd
import pytest

from tangerine import config, pipeline
from tangerine.repositories.duckdb_repo import DuckDBRepository
from tangerine.repository import UnknownAccount

pytestmark = pytest.mark.data

AS_OF = "2024-06"
REFERENCE = pd.Timestamp("2024-06-30")


@pytest.fixture(scope="module")
def asof_path(tmp_path_factory):
    return pipeline.build(as_of=AS_OF, warehouse_dir=tmp_path_factory.mktemp("asof"))


@pytest.fixture(scope="module")
def asof_con(asof_path):
    import duckdb

    con = duckdb.connect(str(asof_path), read_only=True)
    yield con
    con.close()


@pytest.fixture(scope="module")
def profile(asof_con):
    return asof_con.execute("select * from marts.mart_customer_profile").df().set_index("account_id")


@pytest.fixture(scope="module")
def csv_months(data_dir):
    return pd.read_csv(data_dir / "monthly_summary.csv", dtype={"month": str})


@pytest.fixture(scope="module")
def csv_loans(data_dir):
    return pd.read_csv(data_dir / "loans.csv", parse_dates=["loan_start"])


def test_asof_file_name_and_build_info(asof_path):
    assert asof_path.name == f"tangerine_asof_{AS_OF}.duckdb"
    assert DuckDBRepository(asof_path).as_of_month == AS_OF


def test_asof_months_cut(asof_con, profile):
    assert (profile["last_month"] <= AS_OF).all()
    assert asof_con.execute("select max(month) from marts.fact_account_month").fetchone()[0] <= AS_OF
    latest_txn = asof_con.execute("select max(transaction_date) from staging.stg_transactions").fetchone()[0]
    assert pd.Timestamp(latest_txn) <= REFERENCE


def test_asof_accounts_are_those_with_history(profile, csv_months):
    expected = set(csv_months.loc[csv_months["month"] <= AS_OF, "account_id"])
    assert set(profile.index) == expected
    assert len(expected) < 4500  # some accounts did not exist yet


def test_asof_buffer_matches_pandas(profile, csv_months):
    known = csv_months[csv_months["month"] <= AS_OF].sort_values(["account_id", "month"])
    rng = np.random.default_rng(2024)
    for account_id in rng.choice(profile.index.to_numpy(), size=20, replace=False):
        rows = known[known["account_id"] == account_id]
        expected = rows["avg_daily_balance"].tail(6).mean()
        assert profile.at[account_id, "buffer"] == pytest.approx(expected, abs=0.01), account_id


def test_asof_no_future_loans(profile, csv_loans):
    later = set(csv_loans.loc[csv_loans["loan_start"] > REFERENCE, "account_id"]) & set(profile.index)
    assert later, "the cutoff should have loans that start after it"
    rows = profile.loc[sorted(later)]
    assert (rows["running_loan_payment"] == 0).all()
    assert not rows["has_loan"].any()


def test_asof_running_payment_follows_dates(profile, csv_loans):
    loans = csv_loans.set_index("account_id")
    end = pd.Series(
        [start + pd.DateOffset(months=int(m)) for start, m in zip(loans["loan_start"], loans["duration_months"])],
        index=loans.index,
    )
    running = (loans["loan_start"] <= REFERENCE) & (REFERENCE < end)
    for account_id in profile.index.intersection(loans.index):
        want = loans.at[account_id, "monthly_payment"] if running[account_id] else 0.0
        assert profile.at[account_id, "running_loan_payment"] == pytest.approx(want), account_id


def test_asof_no_loan_outcomes(asof_con, profile):
    """Loan status and default are only known later, so an earlier build must not carry them."""
    assert profile["loan_status"].isna().all()
    assert not profile["has_loan_in_debt"].any()
    assert asof_con.execute("select count(*) from staging.stg_loans where is_defaulted is not null "
                            "or loan_status is not null").fetchone()[0] == 0
    assert asof_con.execute("select count(*) from marts.dim_account where loan_is_defaulted is not null"
                            ).fetchone()[0] == 0


def test_asof_no_standing_order_snapshot(asof_con):
    assert asof_con.execute("select count(*) from staging.stg_standing_orders").fetchone()[0] == 0


def test_asof_unknown_account_before_first_month(asof_path, csv_months):
    """Review focus 4: an account whose first month is after the cutoff is absent, not a crash."""
    first = csv_months.groupby("account_id")["month"].min()
    not_yet = int(first[first > AS_OF].index[0])
    repo = DuckDBRepository(asof_path)
    with pytest.raises(UnknownAccount):
        repo.get_profile(not_yet)


def test_default_build_unchanged(tmp_path_factory, data_dir):
    """Review focus 5: a build with no as_of is the 2025-12 build: same file name, 4,500 accounts, judge parity."""
    from tangerine import judge_reference

    path = pipeline.build(warehouse_dir=tmp_path_factory.mktemp("default"))
    assert path.name == "tangerine.duckdb"
    repo = DuckDBRepository(path)
    assert repo.as_of_month == config.LAST_DATA_MONTH
    assert len(repo.account_ids()) == 4500
    oracle = judge_reference.judge_numbers(data_dir)
    for account_id in repo.account_ids():
        got = repo.get_profile(account_id)
        for col in oracle.columns:
            assert got[col] == pytest.approx(oracle.at[account_id, col], abs=0.01), (account_id, col)
    # ...and the 5 twist runways, with the parity rule: same no-shortfall pattern, within one 0.1 step.
    import duckdb

    con = duckdb.connect(str(path), read_only=True)
    try:
        runways = con.execute("select * from marts.mart_shock_runways").df().set_index("account_id").sort_index()
    finally:
        con.close()
    twists = judge_reference.twist_runways(data_dir).sort_index()
    assert runways.index.equals(twists.index)
    for twist in twists.columns:
        a, b = runways[f"runway_{twist}"], twists[twist]
        assert (a.isna() == b.isna()).all(), twist
        assert np.isclose(a.fillna(-1), b.fillna(-1), atol=0.1 + 1e-9).all(), twist
        assert (a.fillna(-1) == b.fillna(-1)).mean() > 0.999, twist


def test_cli_bad_as_of_message():
    import subprocess
    import sys

    r = subprocess.run([sys.executable, "-m", "tangerine.pipeline", "--as-of", "2025-13"],
                       capture_output=True, text=True, cwd=config.PROJECT_ROOT)
    assert r.returncode != 0
    assert 'invalid --as-of "2025-13": use YYYY-MM' in r.stderr
    assert "Traceback" not in r.stderr


def test_as_of_before_data_refuses(tmp_path, csv_months):
    first = csv_months["month"].min()
    with pytest.raises(ValueError, match=first):
        pipeline.build(as_of="2019-01", warehouse_dir=tmp_path)
    assert not any(tmp_path.iterdir()), "nothing should be built for a cutoff before the data"
