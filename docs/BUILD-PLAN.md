# BUILD-PLAN.md: phase roadmap

Goal: `docs/TARGET.md`. Starting point: `docs/AUDIT-REPORT.md` (Dec 9, 2026: 64/64 tests green, ~70–75% of the logic carries over).

Each phase gets its **own detailed plan** in `docs/superpowers/plans/`, written when the previous phase is finished so it matches the real code. Only Phases 0 and 1 are detailed now.

**Every phase ends with:** all tests green, README updated, something runnable, a summary for Jason, and his OK before the next phase.

| Phase | Goal | Done when | Size | Detailed plan |
|---|---|---|---|---|
| **0. Baseline and hygiene** ✅ | Python 3.12 + pinned deps; repo cleanup and archive; teammate details removed; findings pinned by golden tests; fresh-rebuild check; CI | Today's app and tests green on 3.12; findings numbers pinned; CI runs lint + non-data tests on every push | S | `plans/2026-12-09-phase-0-1.md` |
| **1. Engine purity** ✅ | Repository interface; oracle fully independent; money math moved out of `app/plan.py` and `app.js`; `as_of_date`; goal milestones 2/3/6 | Engine tests run on an in-memory repository with no database; parity unchanged; a point-in-time warehouse can be built | M | `plans/2026-12-09-phase-0-1.md` |
| **2. Postgres + dbt** | Compose Postgres; loader CSV → `raw` (incl. transactions); dbt staging + marts + tests + docs; threshold seeds; DB roles; Postgres repository | `dbt build` green; parity passes **against Postgres** for all 4,500; app switches DuckDB/Postgres by config | L | written after Phase 1 |
| **3. Design-spec features** | `income_type`, `mart_real_dips`, `mart_dip_risk`, heads-up light, locked-in money, peer line, watchlist query, time-split backtest; findings F13–F16 | New engine fields tested; F13–F16 pinned; dip numbers reconciled with the archive scripts | M–L | after Phase 2 |
| **4. Backend for real users** | FastAPI routers + Pydantic; SQLAlchemy + Alembic for `app` (users, roles, branches, case notes, actions, audit log); JWT auth; `app_role` + RLS; watchlist + briefing endpoints; **seed script: 5 demo users + the realistic bank case** | API tests incl. "advisor A asks for a branch-B customer → 404"; audit rows on every edit | L | after Phase 3 |
| **5. React frontend (new UI/UX)** | Vite + TS: login, watchlist, customer page (stress test, warning-signs panel, goal milestones 2/3/6 visual, peer line), case notes, manager and admin views | `docker compose up` gives a usable console; component tests + one end-to-end smoke test following the bank case | L | after Phase 4 |
| **6. Orchestration** | Airflow monthly DAG: load → dbt build/test → risk-table re-learning → backtest → drift alarm | DAG runs end to end locally; a failing quality test stops the run | M | after Phase 5 |
| **7. AI copilot** | Provider interface (Gemini first); case-note draft, customer message, monthly briefing, Q&A via engine tools; `AI_ENABLED` default off; human approval; number check against tool output | Full suite green with AI off; AI tests use a fake provider | M | after Phase 6 |
| **8. AWS + IaC + CD** | Terraform: RDS (backups, PITR), ECR, ECS Express (api, web), S3 landing, Secrets Manager, CloudWatch + slow-query log, ECS scheduled task for the pipeline; GitHub Actions build → push → deploy | `terraform apply` → working URL; `terraform destroy` → nothing left running | L | after Phase 7 |
| **9. DBA evidence** | `EXPLAIN ANALYZE` notes for indexes; restore-drill runbook; monitoring docs | A documented, repeated restore test | S | after Phase 8 |

**Phases 0 and 1 are done** (Phase 1 finished Dec 10, 2026). **Next: Phase 2**, once its detailed plan is written against the code as it is now.
