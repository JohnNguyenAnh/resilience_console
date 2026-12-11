-- money_out must equal the sum of its seven parts (to the cent).
-- DuckDB: sql/90_quality/02_money_out_identity.sql
select account_id, month, money_out
from {{ ref('stg_monthly_summary') }}
where abs(money_out - (household_bills + insurance + loan_payments + bank_fees
                       + cash_withdrawals_genuine + card_withdrawals + transfers_out_other)) > 0.01
