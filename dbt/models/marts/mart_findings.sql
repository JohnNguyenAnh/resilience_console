-- Every headline number used in the pitch, computed from the marts. DuckDB: sql/20_marts/11_mart_findings.sql.
-- findings.py adds the AUC / bootstrap numbers (easier in Python) and writes reports/findings.md.
-- Grain: one row per (finding_id, metric).
--
-- Port notes: DuckDB builds this table with one INSERT per finding; a dbt model is one SELECT, so the findings
-- are UNION ALLed, each value cast to double precision and each n to bigint (the DuckDB table's declared types).
-- F9 sums bigint counts, which Postgres returns as numeric: cast back, or the whole n column widens to numeric.
-- median -> percentile_cont(0.5); avg(bool::integer) -> cast to double first (Postgres avg(integer) is numeric).
-- Boundary rows for every threshold here: dbt unit test findings_thresholds.

-- F1 · Overdraft before the loan -> default
select 'F1' as finding_id, 'Going below zero before the loan predicts default' as finding,
       'loans whose account went below zero before the loan' as metric,
       count(*)::double precision as value, 'loans' as unit, count(*)::bigint as n, 'mart_loan_preloan' as source
from {{ ref('mart_loan_preloan') }} where pre_loan_was_overdrawn
union all
select 'F1', 'Going below zero before the loan predicts default',
       'default rate of those loans', avg(is_defaulted::integer::double precision), 'share', count(*), 'mart_loan_preloan'
from {{ ref('mart_loan_preloan') }} where pre_loan_was_overdrawn
union all
select 'F1', 'Going below zero before the loan predicts default',
       'default rate of loans that never went below zero before', avg(is_defaulted::integer::double precision), 'share',
       count(*), 'mart_loan_preloan'
from {{ ref('mart_loan_preloan') }} where not pre_loan_was_overdrawn

-- F2 · Volatility beats buffer size
union all
select 'F2', 'Unsteady income, not small savings, predicts default',
       'default rate, ' || group_label || ' of pre-loan income volatility', default_rate, 'share', loans,
       'mart_default_drivers'
from {{ ref('mart_default_drivers') }} where driver = 'pre_loan_income_cv' and group_order in (1, 4)
union all
select 'F2', 'Unsteady income, not small savings, predicts default',
       'median pre-loan buffer (months of spending), ' || case when is_defaulted then 'defaulters' else 'non-defaulters' end,
       percentile_cont(0.5) within group (order by buffer_months), 'months', count(*), 'mart_loan_preloan'
from {{ ref('mart_loan_preloan') }} group by is_defaulted

-- F3 · Payment burden
union all
select 'F3', 'A heavy loan payment raises default risk',
       'default rate, ' || group_label || ' of payment / income', default_rate, 'share', loans, 'mart_default_drivers'
from {{ ref('mart_default_drivers') }} where driver = 'payment_to_income' and group_order in (1, 4)

-- F4 · Balance slide before the first overdraft
union all
select 'F4', 'Savings slide for ~3 months before the first overdraft',
       'median balance as share of 12-month peak, ' || months_before_first_overdraft || ' month(s) before first overdraft',
       median_balance_vs_12m_peak, 'share', accounts, 'mart_balance_slide_summary'
from {{ ref('mart_balance_slide_summary') }} where months_before_first_overdraft <= 4

-- F5 · The EI twist across the whole bank (judge formula, judge-rounded runway)
union all
select 'F5', 'Job loss with EI 55%: a third of customers run out within 6 months', metric, value, 'accounts', 4500,
       'mart_shock_runways'
from (
    select 'accounts with runway 0 (buffer already gone)' as metric,
           count(*) filter (where runway_job_loss_ei55 = 0) as value from {{ ref('mart_shock_runways') }}
    union all select 'accounts that run out in under 3 months (incl. 0)',
           count(*) filter (where runway_job_loss_ei55 < 3) from {{ ref('mart_shock_runways') }}
    union all select 'accounts that run out in under 6 months (incl. 0)',
           count(*) filter (where runway_job_loss_ei55 < 6) from {{ ref('mart_shock_runways') }}
    union all select 'accounts with no shortfall even on EI',
           count(*) filter (where runway_job_loss_ei55 is null) from {{ ref('mart_shock_runways') }}
    union all select 'accounts with no shortfall and no shock',
           count(*) filter (where runway_no_shock is null) from {{ ref('mart_shock_runways') }}
) f5

-- F6 · Medians hide lean months
union all
select 'F6', 'Medians hide lean months',
       'share of accounts where >= 20% of months had income below 55% of their own median',
       avg((lean_month_share >= 0.20)::integer::double precision), 'share', count(*), 'mart_customer_profile'
from {{ ref('mart_customer_profile') }}

-- F7 · Pensioners break the job-loss twist
union all
select 'F7', 'Pensioners break the job-loss twist', 'pensioner accounts (> 30% of income from pensions)',
       count(*) filter (where is_pensioner), 'accounts', count(*), 'mart_customer_profile'
from {{ ref('mart_customer_profile') }}
union all
select 'F7', 'Pensioners break the job-loss twist',
       'median owner age, ' || case when is_pensioner then 'pensioners' else 'others' end,
       percentile_cont(0.5) within group (order by owner_age_years), 'years', count(*), 'mart_customer_profile'
from {{ ref('mart_customer_profile') }} group by is_pensioner
union all
select 'F7', 'Pensioners break the job-loss twist',
       'median EI-55% runway (no shortfall = 120), ' || case when p.is_pensioner then 'pensioners' else 'others' end,
       percentile_cont(0.5) within group (order by coalesce(r.runway_job_loss_ei55, 120)), 'months', count(*),
       'mart_shock_runways'
from {{ ref('mart_customer_profile') }} p
join {{ ref('mart_shock_runways') }} r on r.account_id = p.account_id
group by p.is_pensioner

-- F8 · Card holders are wealthier
union all
select 'F8', 'Card holders are wealthier',
       'median ' || x.what || ', ' || case when has_card then 'card holders' else 'no card' end,
       x.v, 'CAD', x.n, 'mart_customer_profile'
from (
    select has_card, 'typical income (I)' as what, percentile_cont(0.5) within group (order by typical_income) as v,
           count(*) as n
    from {{ ref('mart_customer_profile') }} group by has_card
    union all
    select has_card, 'buffer (B)', percentile_cont(0.5) within group (order by buffer), count(*)
    from {{ ref('mart_customer_profile') }} group by has_card
) x

-- F9 · Region barely matters
union all
select 'F9', 'Region barely matters', 'lowest regional share under 3 months of EI runway', min(share_under_3), 'share',
       sum(n)::bigint, 'mart_shock_runways'
from (
    select p.branch_region, avg((r.runway_job_loss_ei55 < 3)::integer::double precision) as share_under_3, count(*) as n
    from {{ ref('mart_customer_profile') }} p join {{ ref('mart_shock_runways') }} r on r.account_id = p.account_id
    group by p.branch_region
) by_region
union all
select 'F9', 'Region barely matters', 'highest regional share under 3 months of EI runway', max(share_under_3), 'share',
       sum(n)::bigint, 'mart_shock_runways'
from (
    select p.branch_region, avg((r.runway_job_loss_ei55 < 3)::integer::double precision) as share_under_3, count(*) as n
    from {{ ref('mart_customer_profile') }} p join {{ ref('mart_shock_runways') }} r on r.account_id = p.account_id
    group by p.branch_region
) by_region

-- F11 · Committed obligations (standing orders)
union all
select 'F11', 'A slice of income is already spoken for',
       'median share of typical income committed by standing orders (accounts with income > 0)',
       percentile_cont(0.5) within group (order by committed_share_of_income), 'share', count(*),
       'mart_committed_obligations'
from {{ ref('mart_committed_obligations') }} where committed_share_of_income is not null
union all
select 'F11', 'A slice of income is already spoken for',
       'accounts committing more than half their typical income',
       count(*) filter (where committed_share_of_income > 0.5), 'accounts', count(*), 'mart_committed_obligations'
from {{ ref('mart_committed_obligations') }}
