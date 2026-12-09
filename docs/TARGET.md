# TARGET.md: where this project is going

Status: approved (Dec 7, 2026), updated with the audit decisions (Dec 9, §8). This is the **goal**, not the build plan. The phases are in `docs/BUILD-PLAN.md`.

---

## 1. Why this project exists

A portfolio project for **data engineer / analytics engineer** job applications, built to learn a realistic, full-stack, production-style system. It started as a Sheridan Datathon 2026 entry (Tangerine track, "Resilience Rewired"). The datathon analysis and engine are the brains; this phase rebuilds everything around them the way a real company would.

What a hiring manager should see in 2 minutes on GitHub:
- a real use case with a clear user
- a proper data platform (ingest → warehouse layers → tested models → orchestration)
- a database run like a DBA would (roles, security, backups, migrations, monitoring), backing the CompTIA DataSys+ certification
- a full-stack app (API + frontend) with auth and write paths, not just a dashboard
- responsible AI features
- deployed on AWS with infrastructure as code and CI/CD
- findings backed by honest numbers

## 2. The product: Advisor Console

An **internal web app for bank advisors**, opened in a browser behind a login. It is not a browser extension, desktop app or mobile app.

| Who | What they do |
|---|---|
| **Advisor** | Sees their branch's watchlist of at-risk customers. Opens a customer, runs the stress test (judges' runway + shocks), sees the plan and the "people like you" line, records an action (case note, outreach) |
| **Manager** | Sees all branches, the monthly briefing, and the watchlist backtest |
| **Admin** | Manages users, roles and branch assignments |

Branch = `accounts.district_id`. An advisor only sees customers of the branches they are assigned to, enforced **in the database** (row-level security), not just in the UI.

## 3. Features

**Carried over from the datathon (the judges' formulas must not change; everything else may be improved deliberately):**
- Judges' numbers I, F, S, H, B, P and the runway formula, exactly as in the official README. Parity tests against an independent oracle stay.
- Shocks: job loss with EI (factor + duration), bills increase, one-off repair, combinations.
- Plans: goal plan with **milestones at 2, 3 and 6 months of spending** (2 months is the data-backed safe line and the default; the advisor can switch the target to 3 or 6 and see progress toward each), and backup plan (cut flexible spending 30%, show locked-in money).
- Warning signs panel with two labelled signals: the existing **check-engine light** (loan-default risk, validated AUC 0.752 vs 0.639) and the new **heads-up light** (income dip risk).
- Stress-test additions from `DESIGN-stress-test-peers-watchlist.md`: income type, buffer months, overdraft risk by savings band (cash earners only), heads-up light, "people like you" peer line, watchlist + time-split backtest.

**New:**
- Login, roles (advisor / manager / admin), branch assignments.
- Case notes and actions: create, edit, list per customer, with an **audit log** of who changed what.
- **AI copilot, behind an on/off switch** (`AI_ENABLED`, default **off**; `AI_PROVIDER` = `gemini` first, `claude` later):
  1. auto-drafted case note after a stress test (advisor edits and approves)
  2. drafted customer message from the plan (advisor approves)
  3. monthly briefing after each data refresh
  4. "ask the copilot" Q&A that calls the engine through tools
  - Rules: the AI **never computes money**, it only calls the engine and explains results. A human approves every AI draft. With AI off, the whole app still works and AI buttons are hidden.
- Monthly data refresh pipeline with quality checks, risk-table re-learning, backtest and drift alarm.

## 4. Target stack

| Layer | Choice | Why |
|---|---|---|
| Operational + analytics DB | **PostgreSQL** (local Docker → AWS RDS) | many users writing at once, roles, RLS, backups. DataSys+ territory |
| Schemas | `raw`, `staging`, `marts` (owned by dbt), `app` (owned by the backend) | clear ownership |
| Transformations | **dbt (dbt-postgres)** with tests and docs | the analytics engineer standard |
| Ingest | Python loaders: CSV → S3 (landing) → `raw` | realistic landing-zone pattern |
| Orchestration | **Airflow** (Docker locally) | monthly refresh DAG |
| Analysis / backtests | Python + notebooks (DuckDB allowed here for heavy local analysis) | the real-world OLTP vs analytics split |
| Engine | pure Python package, no DB imports, receives data through a repository interface | testable, reused by API and pipeline |
| Backend | **FastAPI** + Pydantic + SQLAlchemy + **Alembic** (migrations for the `app` schema) | modern standard, automatic API docs |
| Auth | FastAPI with hashed passwords + JWT (Cognito is a possible later swap) | simple, understandable |
| Frontend | **React + TypeScript + Vite** | the standard meaning of "full stack" |
| AI | provider interface: Gemini (free tier) now, Claude later | switchable by config |
| Local dev | Docker Compose: postgres, airflow, api, web | one command to run everything |
| Cloud | AWS: **RDS** Postgres, **ECS Express Mode** (Fargate) for api + web, **ECR**, **S3**, **Secrets Manager**, **CloudWatch** | job-relevant AWS. App Runner is closed to new customers |
| Infra as code | **Terraform** | |
| CI/CD | **GitHub Actions**: lint, tests, dbt tests, build images, deploy | |

**Database administration that must be visible:**
- separate least-privilege roles: `ingest_role`, `transform_role` (dbt), `app_role` (read marts, write `app`), `analyst_ro`
- row-level security on customer data by branch
- indexes justified with `EXPLAIN ANALYZE`
- migrations via Alembic, never hand-edited tables
- backups: RDS automated backups + point-in-time recovery, plus a tested restore procedure in docs
- monitoring: slow-query logging, CloudWatch metrics and alarms
- secrets only in environment / Secrets Manager, never in git

## 5. Non-goals
- Real bank integrations or real customer data.
- Mobile app, browser extension, desktop app.
- Predicting *when* a shock happens (the data does not support it).
- Kubernetes.

## 6. Anti-goals (failure even if it runs)
- Any judge number or runway that no longer matches the official formula.
- AI that produces a dollar figure the engine did not compute.
- The app breaking or erroring when `AI_ENABLED=false`.
- Secrets or credentials committed to the repo.
- An advisor able to read another branch's customers by calling the API directly.
- A stack so large that nothing is finished. Every phase must end runnable and demoable.

## 7. Costs to keep in mind
- Gemini free tier: prompts may be used by Google to improve products. Fine for this public, anonymized dataset; with real bank data use a paid tier.
- AWS: RDS + Fargate + a load balancer cost money monthly. Infrastructure must be destroyable with one `terraform destroy`. Managed Airflow on AWS (MWAA) is expensive, so the cloud pipeline runs as an ECS scheduled task (§8, decision 12).

## 8. Decisions after the audit (Dec 9, 2026)
| # | Topic | Decision |
|---|---|---|
| 1 | `web/dist` "Twin Runway" build | Delete it and `web/node_modules`. The new React app is built from scratch with a new UI/UX. No EI cap for now (optional later as a labelled "realistic EI" scenario using the current maximum from canada.ca) |
| 2 | Goal plan | Milestones 2 / 3 / 6 months, default 2, advisor can switch; shown visually as progress toward each |
| 3 | Raw data | `Tangerine/data/` is the one raw-data folder (gitignored); delete the duplicate `data/` copy. Cleaned data lives in the `staging`/`marts` models. CSVs are never committed; README explains where to get the datathon pack and links the PKDD'99 source |
| 4 | Real-dip evidence | Rebuild from the scripts in `docs/archive/datathon/analysis/`; if dbt numbers differ, the code wins and the doc is corrected |
| 5 | Warning lights | Keep both: check-engine light + heads-up light, one panel |
| 6 | Transactions | Loaded into Postgres `raw` (index / `EXPLAIN ANALYZE` practice); the app does not depend on them |
| 7 | Teammate details | Remove every teammate name, GitHub handle, repo link and branch name from the repo |
| 8 | Agent instructions | Archive the old `claude.md`; a new `CLAUDE.md` points to this file and `BUILD-PLAN.md` |
| 9 | Phase 0 deletes | Approved: `resilience-console-docs/` + zip, `90days_what_if_app/`, `web/dist`, `web/node_modules`, `data/` |
| 10 | Python | 3.12 everywhere (local venv, Docker, CI); dependencies pinned |
| 11 | Demo users | 3 advisors (Prague = district 1, Brno = 54, Ostrava = 74), 1 manager (all branches), 1 admin; fake names; plus a scripted **realistic bank case** (seeded case history + a demo walkthrough of an advisor's day) |
| 12 | Cloud pipeline | Airflow locally; the same steps as an ECS scheduled task on AWS (no MWAA) |
| 13 | Money types | `double precision` in marts (judge parity); `numeric(14,2)` for money stored in `app` tables; documented in the README |

## 9. Working style
- Jason builds to learn. Claude Code explains *why* for each significant change, works in small commits, and stops for review at the end of each phase.
- Every phase ends with: tests passing, README updated, something runnable.
