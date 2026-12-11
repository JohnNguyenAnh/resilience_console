-- How savings drain in the months before a defaulter first goes below zero.
-- DuckDB: sql/20_marts/09_mart_balance_slide.sql (first table).
-- For each defaulted account: in each of the 12 months before its first overdrawn month, that month's
-- average balance divided by the highest monthly average balance in the 12 months up to and including it.
-- Grain: one row per (defaulted account, months_before_first_overdraft).
-- The window is ordered by month and (account_id, month) is unique, so there are no ties to break.
with m as (
    select
        f.account_id,
        f.month,
        f.month_number,
        f.avg_daily_balance,
        f.was_overdrawn,
        max(f.avg_daily_balance) over (
            partition by f.account_id order by f.month rows between 11 preceding and current row
        ) as trailing_12m_peak_balance
    from {{ ref('fact_account_month') }} f
    join {{ ref('stg_loans') }} l on l.account_id = f.account_id
    where l.is_defaulted
),

first_overdraft as (
    select account_id, min(month_number) as first_overdraft_month_number, min(month) as first_overdraft_month
    from m
    where was_overdrawn
    group by account_id
)

select
    m.account_id,
    fo.first_overdraft_month,
    fo.first_overdraft_month_number - m.month_number                  as months_before_first_overdraft,
    m.month,
    m.avg_daily_balance,
    m.trailing_12m_peak_balance,
    m.avg_daily_balance / nullif(m.trailing_12m_peak_balance, 0)      as balance_vs_12m_peak
from m
join first_overdraft fo on fo.account_id = m.account_id
where fo.first_overdraft_month_number - m.month_number between 1 and 12
