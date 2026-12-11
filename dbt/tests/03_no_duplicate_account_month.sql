-- Exactly one row per (account_id, month).
-- DuckDB: sql/90_quality/03_no_duplicate_account_month.sql (Postgres has no "group by all").
select account_id, month, count(*) as n
from {{ ref('stg_monthly_summary') }}
group by account_id, month
having count(*) > 1
