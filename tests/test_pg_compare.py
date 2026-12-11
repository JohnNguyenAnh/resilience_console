"""The comparison helper itself (no database): a tolerance must mean exactly what it says."""
import pandas as pd

from tests.pg_compare import mismatches


def frames(a, b):
    return pd.DataFrame({"k": [1], "x": [a]}), pd.DataFrame({"k": [1], "x": [b]})


def test_atol_zero_means_exact():
    """1e-12 apart is NOT equal at atol=0 (math.isclose's default rel_tol=1e-9 used to hide it)."""
    assert mismatches(*frames(17611.86333333333, 17611.863333333335), ["k"], atol=0) != []
    assert mismatches(*frames(17611.86333333333, 17611.86333333333), ["k"], atol=0) == []


def test_atol_is_absolute_only():
    assert mismatches(*frames(1_000_000.0, 1_000_000.5), ["k"], atol=1e-6) != []  # within rel 1e-6, not abs
    assert mismatches(*frames(1.0, 1.0 + 1e-7), ["k"], atol=1e-6) == []
