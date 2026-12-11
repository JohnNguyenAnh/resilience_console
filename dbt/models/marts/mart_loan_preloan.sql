-- What the bank could see BEFORE it granted each loan. DuckDB: sql/20_marts/07_mart_loan_preloan.sql.
-- Every feature uses only months strictly before the loan-start month, so there is no leakage
-- from the loan's own outcome (status D = "currently in debt" would otherwise show in the balances).
-- This is the table used for every default analysis.
-- Grain: one row per loan_id (682 rows, 76 defaults).
--
-- Port notes: median -> percentile_cont(0.5), quantile_cont -> percentile_cont(0.25) (tests/test_medians.py).
-- DuckDB's judge_runway_or_cap(buffer, income, spending, one_off=0) -> dbt (buffer_left = buffer, gap = spending - income).
-- row_number() needs no tie-break: one loan per account and (account_id, month) is unique.
with pre as (
    select
        m.*,
        row_number() over (partition by m.account_id order by m.month desc) as months_before_loan
    from {{ ref('fact_account_month') }} m
    join {{ ref('stg_loans') }} l on l.account_id = m.account_id
    where m.month < l.loan_start_month
),

agg as (
    select
        account_id,
        count(*)                                                        as pre_loan_months,
        percentile_cont(0.5) within group (order by money_in)           as pre_loan_typical_income,
        percentile_cont(0.5) within group (order by money_out)          as pre_loan_typical_spending,
        percentile_cont(0.25) within group (order by money_in)          as pre_loan_lean_month_income_p25,
        avg(avg_daily_balance)                                          as pre_loan_avg_balance,
        avg(avg_daily_balance) filter (where months_before_loan <= 6)   as pre_loan_buffer_last_6_months,
        min(min_balance)                                                as pre_loan_lowest_balance,
        sum(days_below_zero)::integer                                   as pre_loan_days_overdrawn,
        stddev_samp(money_in) / nullif(avg(money_in), 0)                as pre_loan_income_cv
    from pre
    group by account_id
)

select
    l.loan_id,
    l.account_id,
    l.loan_start_month,
    l.loan_status,
    l.is_defaulted,
    l.monthly_payment,
    l.loan_amount,
    l.duration_months,
    a.pre_loan_months,
    a.pre_loan_typical_income,
    a.pre_loan_typical_spending,
    a.pre_loan_lean_month_income_p25,
    a.pre_loan_avg_balance,
    a.pre_loan_buffer_last_6_months,
    a.pre_loan_lowest_balance,
    a.pre_loan_days_overdrawn,
    a.pre_loan_days_overdrawn > 0                                   as pre_loan_was_overdrawn,
    a.pre_loan_income_cv,
    l.monthly_payment / nullif(a.pre_loan_typical_income, 0)       as payment_to_income,
    a.pre_loan_avg_balance / nullif(a.pre_loan_typical_spending, 0) as buffer_months,
    -- Judge runway formula on pre-loan data, with the new loan payment added to spending
    -- (the question the bank faced: can they carry this payment?). 120 = no shortfall / capped.
    {{ judge_runway_or_cap('a.pre_loan_buffer_last_6_months',
                           '(a.pre_loan_typical_spending + l.monthly_payment) - a.pre_loan_typical_income') }}
                                                                    as judge_runway_with_loan,
    {{ judge_runway_or_cap('a.pre_loan_buffer_last_6_months',
                           '(a.pre_loan_typical_spending + l.monthly_payment) - 0.55 * a.pre_loan_typical_income') }}
                                                                    as judge_ei55_runway_with_loan,
    {{ judge_runway_or_cap('a.pre_loan_buffer_last_6_months',
                           '(a.pre_loan_typical_spending + l.monthly_payment) - a.pre_loan_lean_month_income_p25') }}
                                                                    as stress_runway_with_loan
from {{ ref('stg_loans') }} l
join agg a on a.account_id = l.account_id
