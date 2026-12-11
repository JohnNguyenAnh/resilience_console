-- Runway (months the buffer lasts) under each twist. DuckDB: sql/20_marts/06_mart_shock_runways.sql.
-- Grain: one row per account_id (4,500 rows). NULL = no shortfall under that twist.
--
-- Port note: DuckDB's macro takes (buffer, income, spending, one_off); the dbt macro takes the two
-- quantities the formula uses: buffer_left = buffer - one_off and gap = spending - income.
-- Rounding: Postgres rounds the decimal it reads from the double (numeric), DuckDB rounds the binary
-- double, so a value on an exact .x5 boundary can land one 0.1 step apart (see macros/judge_runway.sql).
with p as (
    select
        account_id,
        typical_income          as i,
        typical_spending        as s,
        typical_household_bills as h,
        buffer                  as b,
        lean_month_income_p25   as i_lean
    from {{ ref('mart_customer_profile') }}
)

select
    account_id,
    -- Judge formula
    {{ judge_runway('b',     's - i') }}                      as runway_no_shock,
    {{ judge_runway('b',     's - 0.55 * i') }}               as runway_job_loss_ei55,
    {{ judge_runway('b',     '(s + 0.15 * h) - i') }}         as runway_bills_up_15,
    {{ judge_runway('b - s', 's - i') }}                      as runway_furnace_1_month,
    {{ judge_runway('b',     '(s + 0.15 * h) - 0.55 * i') }}  as runway_job_loss_plus_bills,
    -- Our stress-adjusted version: same formula, but income = a lean (25th-percentile) month
    {{ judge_runway('b',     's - i_lean') }}                 as stress_runway_no_shock,
    {{ judge_runway('b',     's - 0.55 * i_lean') }}          as stress_runway_job_loss_ei55
from p
