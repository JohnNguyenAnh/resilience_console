-- Schemas and least-privilege roles for the local Postgres warehouse.
-- Runs ONCE, as the superuser, when the postgres container starts on an EMPTY volume
-- (docker-entrypoint-initdb.d). To run it again: docker compose down -v && docker compose up -d postgres
--
--   group role (NOLOGIN)  login user     may do
--   ingest_role           tg_ingest      own raw: load the CSVs (nothing else)
--   transform_role        tg_transform   read raw; own staging + marts (dbt)
--   app_role              tg_app         read marts only (the web app)
--   analyst_ro            tg_analyst     read staging + marts (ad-hoc SQL, GUIs)
-- Schema app is reserved for Phase 4 (users, case notes); nobody but the superuser may use it yet.
--
-- Passwords come from the container environment (docker-compose.yml passes them from .env).

\set ON_ERROR_STOP on
\getenv ingest_pw TG_PG_INGEST_PASSWORD
\getenv transform_pw TG_PG_TRANSFORM_PASSWORD
\getenv app_pw TG_PG_APP_PASSWORD
\getenv analyst_pw TG_PG_ANALYST_PASSWORD

-- psql variables are not expanded inside $$ blocks, so hand the passwords over in a temp table.
create temp table login_users (login text, grp text, env_var text, pw text);
insert into login_users values
    ('tg_ingest',    'ingest_role',    'TG_PG_INGEST_PASSWORD',    :'ingest_pw'),
    ('tg_transform', 'transform_role', 'TG_PG_TRANSFORM_PASSWORD', :'transform_pw'),
    ('tg_app',       'app_role',       'TG_PG_APP_PASSWORD',       :'app_pw'),
    ('tg_analyst',   'analyst_ro',     'TG_PG_ANALYST_PASSWORD',   :'analyst_pw');

-- ── Lock the database down first ─────────────────────────────────────────────
do $$ begin
    execute format('revoke all on database %I from public', current_database());
end $$;
revoke all on schema public from public;

-- ── Group roles (hold the privileges) and login users (one per group) ────────
create role ingest_role nologin;
create role transform_role nologin;
create role app_role nologin;
create role analyst_ro nologin;

do $$
declare u record;
begin
    for u in select * from login_users loop
        if coalesce(u.pw, '') = '' then
            raise exception '% is empty: set it in .env (see .env.example), then docker compose down -v', u.env_var;
        end if;
        execute format('create role %I login password %L', u.login, u.pw);
        execute format('grant %I to %I', u.grp, u.login);
        -- Sessions run AS the group, so tables a login creates are owned by the group and the
        -- default privileges below (declared "for role <group>") apply to them.
        execute format('alter role %I set role %I', u.login, u.grp);
        execute format('grant connect on database %I to %I', current_database(), u.grp);
    end loop;
end $$;
drop table login_users;

-- ── Schemas ──────────────────────────────────────────────────────────────────
create schema raw authorization ingest_role;
create schema staging authorization transform_role;
create schema marts authorization transform_role;
create schema app;  -- owned by the superuser; no grants until Phase 4

-- dbt unit tests build their input fixtures as temp tables; only the transform role needs this.
do $$ begin
    execute format('grant temporary on database %I to transform_role', current_database());
end $$;

-- transform reads raw, including tables the loader creates later
grant usage on schema raw to transform_role;
alter default privileges for role ingest_role in schema raw grant select on tables to transform_role;

-- app reads marts; analyst reads staging + marts, including tables dbt creates later
grant usage on schema marts to app_role, analyst_ro;
grant usage on schema staging to analyst_ro;
alter default privileges for role transform_role in schema marts grant select on tables to app_role, analyst_ro;
alter default privileges for role transform_role in schema staging grant select on tables to analyst_ro;
