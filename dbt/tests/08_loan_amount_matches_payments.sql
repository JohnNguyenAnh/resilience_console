-- loan amount = duration_months x monthly_payment (within $1).
-- DuckDB: sql/90_quality/08_loan_amount_matches_payments.sql
select loan_id, loan_amount, duration_months, monthly_payment
from {{ ref('stg_loans') }}
where abs(loan_amount - duration_months * monthly_payment) >= 1
