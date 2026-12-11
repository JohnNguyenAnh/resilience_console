"""The dbt wrapper's console handling (no database needed)."""
import os
import subprocess
import sys

ARROW = "\u2192"  # dbt's unit-test diff marker; not in the Windows console code page (cp1252)


def run_snippet(code: str) -> subprocess.CompletedProcess:
    env = {k: v for k, v in os.environ.items() if k not in ("PYTHONIOENCODING", "PYTHONUTF8")}
    return subprocess.run([sys.executable, "-c", code], capture_output=True, env=env)


def test_utf8_console_prints_dbt_diff_arrows():
    """After use_utf8_console(), printing dbt's arrow works even where the console defaults to cp1252,
    and child processes inherit PYTHONIOENCODING=utf-8."""
    result = run_snippet("import os\nfrom tangerine import dbt_run\ndbt_run.use_utf8_console()\n"
                         f"print({ARROW!r}, os.environ['PYTHONIOENCODING'])")
    assert result.returncode == 0, result.stderr.decode(errors="replace")
    assert result.stdout.decode("utf-8").split() == [ARROW, "utf-8"]
