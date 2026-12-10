-- At most one loan per account.
-- Status: A = finished, repaid | B = finished, defaulted | C = running, OK | D = running, in debt.
-- "Still running" is decided by DATES at the build's reference date: loan_start <= date < loan_start + duration.
-- For the full-data build this is identical to status C or D (checked: 0 of 682 loans differ).
-- Point-in-time: loans that start after the reference date are left out, and the status / defaulted columns
-- (only known at the end of the data) are NULL in an earlier build. Grain: one row per loan_id.
with loans as (
    select
        *,
        (loan_start::date + make_interval(months => duration_months::integer))::date as end_date
    from {{ source('raw', 'loans') }}
    where loan_start::date <= date '{{ var("reference_date") }}'
)
select
    loan_id::integer                                    as loan_id,
    account_id::integer                                 as account_id,
    loan_start::date                                    as loan_start_date,
    to_char(loan_start::date, 'YYYY-MM')                as loan_start_month,
    end_date                                            as loan_end_date,
    amount::double precision                            as loan_amount,
    duration_months::integer                            as duration_months,
    monthly_payment::double precision                   as monthly_payment,
    case when {{ is_full_data() }} then status end          as loan_status,
    case when {{ is_full_data() }} then status_meaning end  as loan_status_meaning,
    loan_start::date <= date '{{ var("reference_date") }}'
        and date '{{ var("reference_date") }}' < end_date  as is_running,
    case when {{ is_full_data() }} then defaulted = 1 end   as is_defaulted
from loans
