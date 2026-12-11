-- Everything the engine needs to know about one customer. DuckDB: sql/20_marts/05_mart_customer_profile.sql.
-- THE ENGINE READS ONLY THIS TABLE. Grain: one row per account_id (4,500 rows).
--
-- Judge numbers (exact official definitions, Tangerine/README.md):
--   typical_income           = I = median(money_in)                                  over ALL months
--   typical_fixed_costs      = F = median(household_bills + insurance + loan_payments)
--   typical_spending         = S = median(money_out)
--   typical_household_bills  = H = median(household_bills)
--   buffer                   = B = mean(avg_daily_balance) over the LAST 6 rows by month
--   running_loan_payment     = P = loans.monthly_payment if the loan is running at the build's reference date
--                                  (start <= date < end; for the full 2025-12 build = status C or D), else 0
--
-- Port notes (DuckDB -> Postgres):
--   median(x)             -> percentile_cont(0.5)  within group (order by x)  (both interpolate; tests/test_medians.py)
--   quantile_cont(x, .25) -> percentile_cont(0.25) within group (order by x)
--   avg(bool::integer)    -> cast to double first: Postgres avg(integer) returns numeric, DuckDB returns double.
with thresholds as (
    select
        max(threshold_value) filter (where threshold_name = 'volatile_income_cv')      as volatile_cv,
        max(threshold_value) filter (where threshold_name = 'pensioner_income_share')  as pensioner_share,
        max(threshold_value) filter (where threshold_name = 'balance_slide_ratio')     as slide_ratio,
        max(threshold_value) filter (where threshold_name = 'short_history_months')    as short_months
    from {{ ref('config_thresholds') }}
),

per_account as (
    select
        account_id,
        percentile_cont(0.5) within group (order by money_in)                as typical_income,
        percentile_cont(0.5) within group (order by fixed_costs)             as typical_fixed_costs,
        percentile_cont(0.5) within group (order by money_out)               as typical_spending,
        percentile_cont(0.5) within group (order by household_bills)         as typical_household_bills,
        avg(avg_daily_balance) filter (where months_from_end <= 6)           as buffer,
        percentile_cont(0.5) within group (order by discretionary_spending)  as typical_discretionary_spending,
        percentile_cont(0.25) within group (order by money_in)               as lean_month_income_p25,
        count(*)                                                             as months_of_history,
        min(month)                                                           as first_month,
        max(month)                                                           as last_month,
        stddev_samp(money_in) / nullif(avg(money_in), 0)                     as income_volatility_cv,
        avg(is_lean_month::integer::double precision)                        as lean_month_share,
        coalesce(sum(pension_in) / nullif(sum(money_in), 0), 0)              as pension_income_share,
        coalesce(sum(cash_deposits) / nullif(sum(money_in), 0), 0)           as cash_income_share,
        sum(days_below_zero)::integer                                        as total_days_overdrawn,
        coalesce(sum(days_below_zero) filter (where months_from_end <= 6), 0)::integer as days_overdrawn_last_6_months,
        max(avg_daily_balance) filter (where months_from_end = 1)            as last_month_avg_balance,
        max(avg_daily_balance) filter (where months_from_end <= 12)          as peak_avg_balance_last_12_months
    from {{ ref('fact_account_month') }}
    group by account_id
)

select
    p.account_id,

    -- ── Judge numbers ────────────────────────────────────────────────────
    p.typical_income,
    p.typical_fixed_costs,
    p.typical_spending,
    p.typical_household_bills,
    p.buffer,
    case when a.loan_is_running then a.loan_monthly_payment else 0.0 end   as running_loan_payment,

    -- ── Context for the plan and the stress test ─────────────────────────
    p.typical_discretionary_spending,
    p.lean_month_income_p25,
    p.typical_income - p.typical_spending                                  as typical_monthly_surplus,
    p.buffer / nullif(p.typical_spending, 0)                               as buffer_months_of_spending,
    p.months_of_history,
    p.first_month,
    p.last_month,

    -- ── Risk features ────────────────────────────────────────────────────
    p.income_volatility_cv,
    p.lean_month_share,
    p.pension_income_share,
    p.cash_income_share,
    p.total_days_overdrawn > 0                                             as ever_overdrawn,
    p.total_days_overdrawn,
    p.days_overdrawn_last_6_months,
    p.last_month_avg_balance / nullif(p.peak_avg_balance_last_12_months, 0) as balance_vs_12m_peak,

    -- ── Who / where ──────────────────────────────────────────────────────
    a.owner_age_years,
    a.owner_gender,
    a.branch_region,
    a.has_card,
    a.best_card_type,
    a.has_loan,
    a.loan_status,
    a.loan_monthly_payment,
    a.loan_end_date,

    -- ── Flags (thresholds in the config_thresholds seed; all strict comparisons) ─
    coalesce(p.income_volatility_cv > t.volatile_cv, false)                as is_volatile_income,
    p.pension_income_share > t.pensioner_share                             as is_pensioner,
    p.total_days_overdrawn > 0                                             as has_overdraft_history,
    coalesce(p.last_month_avg_balance / nullif(p.peak_avg_balance_last_12_months, 0) < t.slide_ratio, false)
                                                                           as is_balance_sliding,
    coalesce(a.loan_status = 'D', false)                                   as has_loan_in_debt,
    p.months_of_history < t.short_months                                   as has_short_history,
    p.last_month < '{{ var("last_data_month") }}'                          as is_stale_account,
    p.buffer <= 0                                                          as has_negative_buffer,
    p.typical_income = 0                                                   as has_zero_income
from per_account p
join {{ ref('dim_account') }} a on a.account_id = p.account_id
cross join thresholds t
