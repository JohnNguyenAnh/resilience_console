"""The data-quality checks of the DuckDB pipeline (sql/90_quality) run in dbt as singular tests (dbt/tests).

A singular test is a SELECT that must return no rows; `dbt build` fails if any returns rows.
"""
import pytest

from tangerine import config

DBT_TESTS = config.PROJECT_ROOT / "dbt" / "tests"
QUALITY_SQL = config.SQL_DIR / config.SQL_QUALITY_FOLDER


def test_every_quality_check_is_a_dbt_test():
    """Same file names on both sides, so a check added to one cannot be forgotten in the other."""
    duck = sorted(p.stem for p in QUALITY_SQL.glob("*.sql"))
    dbt = sorted(p.stem for p in DBT_TESTS.glob("*.sql"))
    assert len(duck) == 10 and dbt == duck, f"only DuckDB: {set(duck) - set(dbt)}, only dbt: {set(dbt) - set(duck)}"


@pytest.mark.data
@pytest.mark.postgres
def test_dbt_quality_checks_pass():
    """Every singular test returns no rows on the full build; dbt prints the failing check otherwise.
    dbt itself must find all ten (an empty selection would also "pass")."""
    from dbt.cli.main import dbtRunner

    from tangerine import dbt_run

    dbt_run.export_env()
    listed = dbtRunner().invoke(["--quiet", "ls", "--resource-type", "test", "--select", "test_type:singular",
                                 "--output", "name", "--project-dir", str(dbt_run.DBT_DIR),
                                 "--profiles-dir", str(dbt_run.DBT_DIR)]).result
    assert sorted(listed) == sorted(p.stem for p in QUALITY_SQL.glob("*.sql"))
    assert dbt_run.run(["test", "--select", "test_type:singular"]), "a quality check failed: see the dbt output above"
