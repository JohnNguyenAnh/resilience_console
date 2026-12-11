-- money_in must equal cash_deposits + transfers_in + pension_in + interest_in (to the cent).
-- DuckDB: sql/90_quality/01_money_in_identity.sql
select account_id, month, money_in, cash_deposits + transfers_in + pension_in + interest_in as parts
from {{ ref('stg_monthly_summary') }}
where abs(money_in - (cash_deposits + transfers_in + pension_in + interest_in)) > 0.01
