-- Every account has monthly_summary rows.
-- DuckDB: sql/90_quality/04_every_account_has_months.sql
select a.account_id
from {{ ref('stg_accounts') }} a
where not exists (select 1 from {{ ref('stg_monthly_summary') }} m where m.account_id = a.account_id)
