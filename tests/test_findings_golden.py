"""Golden tests: pin every number published in reports/findings.md (F0-F11 and the F10 AUCs).

These are characterization tests. They passed on the warehouse as it was on Dec 9, 2026, and
their job is to fail if a later refactor (repository layer, Postgres, dbt) moves a finding.
If a finding is *meant* to change, regenerate reports/findings.md and update the literal here
in the same commit, with the reason in the commit message.

Functions from src/tangerine/findings.py used here:
- load()                -> the marts, incl. mart_findings (finding_id, metric, value, n, unit)
- loan_outcome_counts() -> the F0 account and loan counts
- stress_vs_judge()     -> the F10 AUC table and the paired-bootstrap differences

Tolerances follow what the report prints: counts and n are exact; shares and AUCs use
abs=0.001; dollars, months and years allow only the report's own display rounding.
"""
import pytest

from tangerine import findings

pytestmark = pytest.mark.data

SHARE = 0.001        # shares (printed as 0.1%) and AUCs (printed to 3 decimals)
CAD = 0.5            # printed as whole dollars
TWO_DP = 0.005       # values < 10 printed with 2 decimals
ONE_DP = 0.05        # values >= 10 printed with 1 decimal
EXACT = 0

# (finding_id, metric as printed in reports/findings.md, value, n, tolerance)
FINDINGS = [
    ("F1", "loans whose account went below zero before the loan", 27, 27, EXACT),
    ("F1", "default rate of those loans", 1.000, 27, SHARE),
    ("F1", "default rate of loans that never went below zero before", 0.075, 655, SHARE),
    ("F2", "default rate, Q1 (lowest) of pre-loan income volatility", 0.041, 171, SHARE),
    ("F2", "default rate, Q4 (highest) of pre-loan income volatility", 0.228, 171, SHARE),
    ("F2", "median pre-loan buffer (months of spending), non-defaulters", 2.01, 606, TWO_DP),
    ("F2", "median pre-loan buffer (months of spending), defaulters", 1.84, 76, TWO_DP),
    ("F3", "default rate, Q1 (lowest) of payment / income", 0.041, 171, SHARE),
    ("F3", "default rate, Q4 (highest) of payment / income", 0.199, 171, SHARE),
    ("F4", "median balance as share of 12-month peak, 1 month(s) before first overdraft", 0.244, 76, SHARE),
    ("F4", "median balance as share of 12-month peak, 2 month(s) before first overdraft", 0.434, 76, SHARE),
    ("F4", "median balance as share of 12-month peak, 3 month(s) before first overdraft", 0.581, 76, SHARE),
    ("F4", "median balance as share of 12-month peak, 4 month(s) before first overdraft", 0.659, 76, SHARE),
    ("F5", "accounts with runway 0 (buffer already gone)", 25, 4500, EXACT),
    ("F5", "accounts that run out in under 3 months (incl. 0)", 435, 4500, EXACT),
    ("F5", "accounts that run out in under 6 months (incl. 0)", 1578, 4500, EXACT),
    ("F5", "accounts with no shortfall even on EI", 234, 4500, EXACT),
    ("F5", "accounts with no shortfall and no shock", 3315, 4500, EXACT),
    ("F6", "share of accounts where >= 20% of months had income below 55% of their own median",
     0.191, 4500, SHARE),
    ("F7", "pensioner accounts (> 30% of income from pensions)", 740, 4500, EXACT),
    ("F7", "median owner age, others", 39.0, 3760, ONE_DP),
    ("F7", "median owner age, pensioners", 71.0, 740, ONE_DP),
    ("F7", "median EI-55% runway (no shortfall = 120), others", 7.00, 3760, TWO_DP),
    ("F7", "median EI-55% runway (no shortfall = 120), pensioners", 35.4, 740, ONE_DP),
    ("F8", "median typical income (I), card holders", 13620, 892, CAD),
    ("F8", "median typical income (I), no card", 5758, 3608, CAD),
    ("F8", "median buffer (B), no card", 19145, 3608, CAD),
    ("F8", "median buffer (B), card holders", 35792, 892, CAD),
    ("F9", "lowest regional share under 3 months of EI runway", 0.078, 4500, SHARE),
    ("F9", "highest regional share under 3 months of EI runway", 0.119, 4500, SHARE),
    ("F11", "median share of typical income committed by standing orders (accounts with income > 0)",
     0.339, 4486, SHARE),
    ("F11", "accounts committing more than half their typical income", 1318, 4500, EXACT),
]

# F10: (score, AUC, CI low, CI high, n loans)
F10_AUC = [
    ("Stress runway (lean-month income, + loan payment)", 0.752, 0.688, 0.812, 682),
    ("Income volatility (CV)", 0.712, 0.652, 0.767, 682),
    ("Lowest balance", 0.681, 0.600, 0.757, 682),
    ("Went below zero (yes/no)", 0.678, 0.627, 0.730, 682),
    ("Payment / income", 0.667, 0.597, 0.732, 682),
    ("Judge EI-55% runway (+ loan payment)", 0.665, 0.587, 0.738, 682),
    ("Judge runway (median income, + loan payment)", 0.639, 0.561, 0.710, 682),
    ("Buffer in months of spending", 0.559, 0.482, 0.632, 667),
]

# F10 paired bootstrap: (comparison, AUC difference, CI low, CI high, share of draws <= 0)
F10_DIFFS = [
    ("stress - judge runway", 0.113, 0.048, 0.180, 0.000),
    ("stress - buffer months", 0.193, 0.113, 0.277, 0.000),
]


@pytest.fixture(scope="module")
def data():
    return findings.load()


@pytest.fixture(scope="module")
def mart_findings(data):
    return data["mart_findings"].set_index(["finding_id", "metric"])


@pytest.fixture(scope="module")
def f10(data):
    return findings.stress_vs_judge(data["mart_loan_preloan"])


def test_every_published_finding_is_pinned(mart_findings):
    """A new or renamed metric in mart_findings must get a golden value here."""
    assert set(mart_findings.index) == {(fid, metric) for fid, metric, *_ in FINDINGS}


@pytest.mark.parametrize("fid, metric, value, n, tol", FINDINGS, ids=[f"{f[0]}:{f[1][:40]}" for f in FINDINGS])
def test_finding_value(mart_findings, fid, metric, value, n, tol):
    row = mart_findings.loc[(fid, metric)]
    assert row["value"] == pytest.approx(value, abs=tol)
    assert int(row["n"]) == n


def test_f0_loan_outcomes(data):
    counts = findings.loan_outcome_counts(data["mart_customer_profile"])
    published = {"accounts": 4500, "loans": 682, "no_loan": 3818,
                 "paid_back": 203, "paying_ok": 403, "defaulted": 76}
    assert {k: counts[k] for k in published} == published


@pytest.mark.parametrize("score, auc, lo, hi, n", F10_AUC, ids=[a[0][:30] for a in F10_AUC])
def test_f10_auc(f10, score, auc, lo, hi, n):
    table, _ = f10
    row = table.loc[score]
    assert row["AUC"] == pytest.approx(auc, abs=SHARE)
    assert row["CI low"] == pytest.approx(lo, abs=SHARE)
    assert row["CI high"] == pytest.approx(hi, abs=SHARE)
    assert int(row["n loans"]) == n


@pytest.mark.parametrize("name, diff, lo, hi, share_le_0", F10_DIFFS, ids=[d[0] for d in F10_DIFFS])
def test_f10_paired_bootstrap(f10, name, diff, lo, hi, share_le_0):
    _, diffs = f10
    row = diffs.loc[name]
    assert row["AUC difference"] == pytest.approx(diff, abs=SHARE)
    assert row["CI low"] == pytest.approx(lo, abs=SHARE)
    assert row["CI high"] == pytest.approx(hi, abs=SHARE)
    assert row["share of draws <= 0"] == pytest.approx(share_le_0, abs=SHARE)
