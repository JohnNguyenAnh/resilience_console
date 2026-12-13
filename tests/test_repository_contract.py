"""The repository contract: DuckDBRepository and PostgresRepository return the SAME objects for the same inputs.

"Same" is strict: equal values, the same Python types, the same dict key order (it decides JSON key order),
and the same exceptions. Floats must be equal exactly (Task 5 showed the marts are bit-identical); if that ever
changes, the difference is printed with both values and types.

Needs the DuckDB warehouse and the Postgres marts built by dbt (see tests/test_dbt_marts_parity.py).
"""
from __future__ import annotations

import json
import random

import pytest
from fastapi.testclient import TestClient

from tangerine import db, engine
from tangerine.engine import PRESETS
from tangerine.repository import UnknownAccount

pytestmark = [pytest.mark.data, pytest.mark.postgres]

# Expected engine differences, by name:
# - last-bit float noise in mart_customer_profile (avg / sum / stddev / percentile interpolation sum in a different
#   order): removed before comparison by design, because both repositories round profile floats to
#   PROFILE_DECIMALS (decision, Task 7). Everything here is then compared EXACTLY.
# - HUGEINT vs bigint (mart_default_drivers.defaults): a plain Python int on both sides, invisible here.
# - build_info.built_at: not part of the repository.
# The API adds one difference by name:
API_BACKEND_KEY = "backend"  # /api/meta reports which backend served it; every other byte must be equal


# ── Fixtures ─────────────────────────────────────────────────────────────────
@pytest.fixture(scope="module")
def duck_repo(warehouse):
    from tangerine.repositories.duckdb_repo import DuckDBRepository

    return DuckDBRepository(warehouse)


@pytest.fixture(scope="module")
def pg_repo():
    from tangerine.repositories.postgres_repo import PostgresRepository

    return PostgresRepository(db.dsn("app"))


@pytest.fixture(scope="module")
def edge_accounts(con):
    """Accounts that stressed earlier tasks, by kind. Every kind must exist, or the test would cover nothing."""
    kinds = {
        "district 69 (NULL unemployment and crime)":
            "select account_id from marts.dim_account where branch_district_id = 69",
        "quiet months (money_in = 0) in the last 12":
            "select distinct account_id from marts.fact_account_month where money_in = 0 and months_from_end <= 12",
        "shortest history":
            "select account_id from marts.mart_customer_profile "
            "where months_of_history = (select min(months_of_history) from marts.mart_customer_profile)",
        "even month count": "select account_id from marts.mart_customer_profile where months_of_history % 2 = 0",
        "negative buffer": "select account_id from marts.mart_customer_profile where has_negative_buffer",
        "zero income": "select account_id from marts.mart_customer_profile where has_zero_income",
        "stale account": "select account_id from marts.mart_customer_profile where is_stale_account",
        "pensioner": "select account_id from marts.mart_customer_profile where is_pensioner",
        "loan in debt": "select account_id from marts.mart_customer_profile where has_loan_in_debt",
        "no shortfall on EI": "select account_id from marts.mart_shock_runways where runway_job_loss_ei55 is null",
    }
    out = {}
    for kind, sql in kinds.items():
        ids = [r[0] for r in con.execute(f"{sql} order by 1 limit 3").fetchall()]
        assert ids, f"no account of kind {kind!r}"
        out[kind] = ids
    return out


@pytest.fixture(scope="module")
def edge_ids(edge_accounts):
    return sorted({a for ids in edge_accounts.values() for a in ids})


# ── The comparison ───────────────────────────────────────────────────────────
def differences(duck, pg, path="") -> list[str]:
    """Every place two objects differ in value, type or key order, as 'path: DuckDB x (type) | Postgres y (type)'."""
    if type(duck) is not type(pg) or (not isinstance(duck, (dict, list)) and duck != pg):
        return [f"{path or '<root>'}: DuckDB {duck!r} ({type(duck).__name__}) | "
                f"Postgres {pg!r} ({type(pg).__name__})"]
    if isinstance(duck, dict):
        if list(duck) != list(pg):
            return [f"{path or '<root>'}: keys/order differ: DuckDB {list(duck)} | Postgres {list(pg)}"]
        return [d for k in duck for d in differences(duck[k], pg[k], f"{path}.{k}")]
    if isinstance(duck, list):
        if len(duck) != len(pg):
            return [f"{path or '<root>'}: DuckDB {len(duck)} items | Postgres {len(pg)} items"]
        return [d for i, (a, b) in enumerate(zip(duck, pg)) for d in differences(a, b, f"{path}[{i}]")]
    return []


def assert_same(duck, pg, what: str):
    diff = differences(duck, pg)
    assert not diff, f"{what}: {len(diff)} difference(s)\n" + "\n".join(diff[:30])


def test_differences_reports_type_value_and_order():
    """The comparison itself must catch what it promises to (a helper that sees nothing proves nothing)."""
    assert differences({"a": 1, "b": [1.0]}, {"a": 1, "b": [1.0]}) == []
    assert differences(1, 1.0) == ["<root>: DuckDB 1 (int) | Postgres 1.0 (float)"]
    assert differences({"a": 1, "b": 2}, {"b": 2, "a": 1})[0].startswith("<root>: keys/order differ")
    assert differences([0.1], [0.1 + 1e-15]) != []
    assert differences({"x": None}, {"x": 0.0}) == [".x: DuckDB None (NoneType) | Postgres 0.0 (float)"]


# ── Method by method ─────────────────────────────────────────────────────────
def test_same_as_of_month(duck_repo, pg_repo):
    assert_same(duck_repo.as_of_month, pg_repo.as_of_month, "as_of_month")


def test_same_account_ids(duck_repo, pg_repo):
    assert len(duck_repo.account_ids()) == 4500
    assert_same(duck_repo.account_ids(), pg_repo.account_ids(), "account_ids()")


def test_same_profiles(duck_repo, pg_repo):
    """All 4,500 profiles: every key, in order, with equal values and types."""
    for account_id in duck_repo.account_ids():
        assert_same(duck_repo.get_profile(account_id), pg_repo.get_profile(account_id), f"get_profile({account_id})")


def test_profiles_are_rounded_in_both(duck_repo, pg_repo):
    """Every float of every profile is already at PROFILE_DECIMALS on both sides (round_profile is applied)."""
    from tangerine.repository import PROFILE_DECIMALS

    for repo in (duck_repo, pg_repo):
        for account_id in repo.account_ids():
            for key, v in repo.get_profile(account_id).items():
                if isinstance(v, float):
                    assert v == round(v, PROFILE_DECIMALS), f"{repo.backend} {account_id}.{key} = {v!r}"


def test_profiles_accept_the_same_id_forms(duck_repo, pg_repo):
    """account_id may arrive as text (a URL) or a numpy int; both backends normalise it the same way."""
    import numpy as np

    for raw in ("72641", np.int64(72641), 72641.0):
        assert_same(duck_repo.get_profile(raw), pg_repo.get_profile(raw), f"get_profile({raw!r})")


@pytest.mark.parametrize("bad", [99999, 0, -1, "abc", None, "20111; drop table marts.dim_account"])
def test_unknown_account_raises_the_same(duck_repo, pg_repo, bad):
    with pytest.raises(UnknownAccount) as d:
        duck_repo.get_profile(bad)
    with pytest.raises(UnknownAccount) as p:
        pg_repo.get_profile(bad)
    assert str(d.value) == str(p.value)


def test_same_recent_months_default(duck_repo, pg_repo):
    """recent_months(id) (6 months, from the in-memory cache) for every account."""
    for account_id in duck_repo.account_ids():
        assert_same(duck_repo.recent_months(account_id), pg_repo.recent_months(account_id),
                    f"recent_months({account_id})")


@pytest.mark.parametrize("n", [-1, 0, 1, 12, 13, 1000])
def test_same_recent_months_edges(duck_repo, pg_repo, edge_ids, n):
    """Edge accounts at the cache boundary (12 cached, 13 read again) and past the whole history (1000)."""
    for account_id in edge_ids:
        assert_same(duck_repo.recent_months(account_id, n), pg_repo.recent_months(account_id, n),
                    f"recent_months({account_id}, {n})")


@pytest.mark.parametrize("bad", [99999, 0])
@pytest.mark.parametrize("n", [6, 13])
def test_recent_months_of_unknown_account_is_empty_in_both(duck_repo, pg_repo, bad, n):
    assert duck_repo.recent_months(bad, n) == [] == pg_repo.recent_months(bad, n)


def test_recent_months_rejects_non_numbers_in_both(duck_repo, pg_repo):
    for repo in (duck_repo, pg_repo):
        with pytest.raises(UnknownAccount):
            repo.recent_months("abc", 13)


def test_same_zones(duck_repo, pg_repo):
    assert len(duck_repo.zones()) == 4
    assert_same(duck_repo.zones(), pg_repo.zones(), "zones()")


def test_edge_accounts_are_covered(edge_accounts):
    """Printed with -s: which accounts stand for which edge case."""
    for kind, ids in edge_accounts.items():
        print(f"{kind}: {ids}")


# ── Through the engine and the API ───────────────────────────────────────────
def test_same_run_output(duck_repo, pg_repo):
    """100 seeded accounts x every preset: engine.run() serialises to the same JSON through both repositories."""
    ids = random.Random(2026).sample(duck_repo.account_ids(), 100)
    for account_id in ids:
        for preset in PRESETS:
            a = json.dumps(engine.run(account_id, preset, duck_repo, horizon=12))
            b = json.dumps(engine.run(account_id, preset, pg_repo, horizon=12))
            assert a == b, f"engine.run({account_id}, {preset}) differs"


@pytest.fixture(scope="module")
def api():
    """Call the app with a chosen repository; returns (status, body bytes)."""
    from app.main import app, get_repo

    client = TestClient(app)

    def call(repo, url):
        app.dependency_overrides[get_repo] = lambda: repo
        try:
            r = client.get(url)
            return r.status_code, r.content
        finally:
            app.dependency_overrides.clear()
    return call


def api_urls(edge_ids):
    from app.main import SHOWCASE

    urls = ["/api/accounts", "/api/plan/99999", "/api/plan/20112"]  # 20112: not an account, gets suggestions
    for account_id in sorted(set(edge_ids) | set(SHOWCASE.values())):
        urls += [f"/api/plan/{account_id}?preset={p}" for p in PRESETS]
        urls += [f"/api/plan/{account_id}?income_factor=0.4&duration_months=3&bills_increase_pct=0.1"
                 f"&one_off_cost=500&target_months=6"]
    return urls


def test_api_serializes_identically(api, duck_repo, pg_repo, edge_ids):
    """Every endpoint's body is byte-for-byte equal on both backends: same numbers, types and key order."""
    for url in api_urls(edge_ids):
        d, p = api(duck_repo, url), api(pg_repo, url)
        assert d[0] == p[0], f"{url}: status DuckDB {d[0]} Postgres {p[0]}"
        assert d[1] == p[1], f"{url}: body differs\n" + "\n".join(
            differences(json.loads(d[1]), json.loads(p[1]))[:30])


def test_api_meta_differs_only_by_backend(api, duck_repo, pg_repo):
    """/api/meta names the backend that served it; everything else (key order included) is identical."""
    d, p = (json.loads(api(r, "/api/meta")[1]) for r in (duck_repo, pg_repo))
    assert (d[API_BACKEND_KEY], p[API_BACKEND_KEY]) == ("duckdb", "postgres")
    del d[API_BACKEND_KEY], p[API_BACKEND_KEY]
    assert_same(d, p, "/api/meta without its backend key")
