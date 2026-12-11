-- Default rate by quartile of each pre-loan driver. DuckDB: sql/20_marts/08_mart_default_drivers.sql.
-- Quartiles are cut on the rank (ties broken by account_id), which gives the same groups as
-- pandas.qcut(x.rank(method="first")): 171 / 170 / 170 / 171 loans. Quartile 1 = lowest value.
-- Note: many loans tie at runway = 120 ("no shortfall"), so the Q3/Q4 split of the runway
-- drivers depends on the tie-break. Q1 (the risky group) does not.
-- Grain: one row per (driver, group).
--
-- Tie-breaking: row_number() orders by (value, account_id) in both engines, and account_id is unique per
-- loan (one loan per account, a quality check), so the ranks, and therefore the quartiles, are fully
-- determined: no engine-specific arbitrary pick. Boundary rows: dbt unit test default_drivers_quartile_cut.
-- Port note: avg(is_defaulted::integer) is cast to double first (Postgres avg(integer) returns numeric).
with long as (
    select account_id, is_defaulted, 'pre_loan_income_cv' as driver, pre_loan_income_cv as value from {{ ref('mart_loan_preloan') }}
    union all
    select account_id, is_defaulted, 'payment_to_income',            payment_to_income            from {{ ref('mart_loan_preloan') }}
    union all
    select account_id, is_defaulted, 'buffer_months',                buffer_months                from {{ ref('mart_loan_preloan') }}
    union all
    select account_id, is_defaulted, 'judge_ei55_runway_with_loan',  judge_ei55_runway_with_loan  from {{ ref('mart_loan_preloan') }}
    union all
    select account_id, is_defaulted, 'stress_runway_with_loan',      stress_runway_with_loan      from {{ ref('mart_loan_preloan') }}
),

ranked as (
    select *,
        row_number() over (partition by driver order by value, account_id) as rnk,
        count(*)     over (partition by driver)                         as n
    from long
    where value is not null
),

bucketed as (
    select *,
        case
            when rnk <= 1 + 0.25 * (n - 1) then 1
            when rnk <= 1 + 0.50 * (n - 1) then 2
            when rnk <= 1 + 0.75 * (n - 1) then 3
            else 4
        end as quartile
    from ranked
)

select
    driver,
    'Q' || quartile || case quartile when 1 then ' (lowest)' when 4 then ' (highest)' else '' end as group_label,
    quartile                                      as group_order,
    count(*)                                      as loans,
    sum(is_defaulted::integer)                    as defaults,
    avg(is_defaulted::integer::double precision)  as default_rate,
    min(value)                                    as min_value,
    max(value)                                    as max_value
from bucketed
group by driver, quartile

union all

select
    'pre_loan_was_overdrawn'          as driver,
    case when pre_loan_was_overdrawn then 'went below zero before the loan' else 'never below zero before the loan' end,
    case when pre_loan_was_overdrawn then 2 else 1 end,
    count(*),
    sum(is_defaulted::integer),
    avg(is_defaulted::integer::double precision),
    null,
    null
from {{ ref('mart_loan_preloan') }}
group by pre_loan_was_overdrawn
