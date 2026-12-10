"""Resilience Console engine package (started as a Sheridan Datathon 2026 entry).

Modules
-------
config           paths, constants and thresholds
pipeline         builds warehouse/tangerine.duckdb from the raw CSVs (python -m tangerine.pipeline)
repository       ProfileRepository: the only way the engine gets data (no database imports)
repositories/    database-backed repositories (duckdb_repo.DuckDBRepository)
engine           profile / shock / judge runway / simulation / plan for one account; takes a repository
check_engine     F10 red / amber / green light; history  recent months for the look-back
cli              one account from the command line (python -m tangerine.cli 72641 --shock job_loss_ei55)
judge_reference  independent pandas re-implementation of the judge formulas (test oracle)
findings         headline numbers, charts and showcase accounts (python -m tangerine.findings)
"""

__version__ = "1.0.0"
