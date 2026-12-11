-- mart_customer_profile has one row per account with any month up to the cutoff (all 4,500 in the
-- full-data build) and no NULL judge numbers.
-- DuckDB: sql/90_quality/07_customer_profile_complete.sql ({{IS_FULL_DATA}} -> the is_full_data() macro).
select 'row count is ' || count(*) as problem from {{ ref('mart_customer_profile') }}
having count(*) <> (select count(distinct account_id) from {{ ref('stg_monthly_summary') }})
    or ({{ is_full_data() }} and count(*) <> 4500)
union all
select 'NULL judge number for account ' || account_id
from {{ ref('mart_customer_profile') }}
where typical_income is null or typical_spending is null or typical_fixed_costs is null
   or typical_household_bills is null or buffer is null or running_loan_payment is null
