-- Raw landing tables in Postgres: one per CSV in Tangerine/data/, columns in the CSV's own order.
-- Run by the loader (src/tangerine/ingest/load_raw.py) as tg_ingest before every load; safe to re-run.
-- Types are explicit and match what DuckDB infers for the reference build:
-- ids bigint, money double precision, dates date, month and bank codes text. Empty CSV fields load as NULL.
-- Changing a column here needs a reset (docker compose down -v) or a manual drop: `if not exists` keeps old tables.

create table if not exists raw.districts (
    district_id               bigint,
    district_name             text,
    region                    text,
    inhabitants               bigint,
    municipalities_under_500  bigint,
    municipalities_500_1999   bigint,
    municipalities_2000_9999  bigint,
    municipalities_over_10000 bigint,
    num_cities                bigint,
    urban_ratio_pct           double precision,
    average_salary            double precision,
    unemployment_rate_2022    double precision,  -- NULL for district 69 in the source
    unemployment_rate_2023    double precision,
    entrepreneurs_per_1000    bigint,
    crimes_2022               bigint,            -- NULL for district 69 in the source
    crimes_2023               bigint
);

create table if not exists raw.accounts (
    account_id     bigint,
    district_id    bigint,
    frequency      text,
    account_opened date
);

create table if not exists raw.clients (
    client_id   bigint,
    gender      text,
    birth_date  date,
    district_id bigint
);

create table if not exists raw.dispositions (
    disposition_id bigint,
    client_id      bigint,
    account_id     bigint,
    type           text
);

create table if not exists raw.cards (
    card_id        bigint,
    disposition_id bigint,
    card_type      text,
    issued         date
);

create table if not exists raw.loans (
    loan_id         bigint,
    account_id      bigint,
    loan_start      date,
    amount          double precision,
    duration_months bigint,
    monthly_payment double precision,
    status          text,
    status_meaning  text,
    defaulted       bigint
);

create table if not exists raw.standing_orders (
    order_id   bigint,
    account_id bigint,
    to_bank    text,
    to_account text,
    amount     double precision,
    purpose    text
);

create table if not exists raw.monthly_summary (
    account_id               bigint,
    month                    text,  -- YYYY-MM, kept as text (decision: month stays text)
    money_in                 double precision,
    money_out                double precision,
    cash_deposits            double precision,
    transfers_in             double precision,
    pension_in               double precision,
    interest_in              double precision,
    household_bills          double precision,
    insurance                double precision,
    loan_payments            double precision,
    bank_fees                double precision,
    cash_withdrawals_genuine double precision,
    card_withdrawals         double precision,
    transfers_out_other      double precision,
    month_end_balance        double precision,
    min_balance              double precision,
    avg_daily_balance        double precision,
    days_below_zero          double precision  -- whole numbers, but 6,387 rows are written as "n.0"; staging casts to integer
);

create table if not exists raw.transactions (
    transaction_id  bigint,
    account_id      bigint,
    date            date,
    direction       text,
    operation       text,
    purpose         text,
    amount          double precision,
    signed_amount   double precision,
    balance         double precision,
    partner_bank    text,
    partner_account text
);

-- One row per table per load run: which file (and which exact bytes) each load came from.
create table if not exists raw._load_log (
    table_name  text        not null,
    file_name   text        not null,
    file_sha256 text        not null,
    row_count   integer     not null,
    loaded_at   timestamptz not null default now()
);
