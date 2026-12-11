-- Every monthly measure for every account (star-schema fact). DuckDB: sql/20_marts/04_fact_account_month.sql.
-- Grain: one row per (account_id, month). 185,326 rows.
--
-- Port note: DuckDB computes the median as a window, median(money_in) over (partition by account_id).
-- Postgres does not allow percentile_cont as a window function, so the per-account median is computed
-- once in a CTE and joined back. Both interpolate between the two middle values on an even month count
-- (pinned in tests/test_medians.py), so the result is the same.
-- row_number() needs no tie-break: (account_id, month) is unique (a dbt test checks it).
with thresholds as (
    select max(threshold_value) filter (where threshold_name = 'lean_month_income_ratio') as lean_ratio
    from {{ ref('config_thresholds') }}
),

medians as (
    select
        account_id,
        percentile_cont(0.5) within group (order by money_in) as median_money_in
    from {{ ref('stg_monthly_summary') }}
    group by account_id
)

select
    m.*,
    row_number() over (partition by m.account_id order by m.month)       as month_number,
    row_number() over (partition by m.account_id order by m.month desc)  as months_from_end,
    m.money_in < t.lean_ratio * md.median_money_in                        as is_lean_month,
    m.days_below_zero > 0                                                 as was_overdrawn
from {{ ref('stg_monthly_summary') }} m
join medians md on md.account_id = m.account_id
cross join thresholds t
