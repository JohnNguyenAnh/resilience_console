-- staging.stg_loans — at most one loan per account.
-- Status: A = finished, repaid | B = finished, defaulted | C = running, OK | D = running, in debt.
-- "Still running" is decided by DATES at the build's reference date: loan_start <= date < loan_start + duration.
-- For the full-data build (2025-12-31) this is identical to status C or D (checked: 0 of 682 loans differ).
-- Point-in-time: loans that start after the reference date are left out, and the status / defaulted columns
-- (only known at the end of the data) are NULL in an earlier build.
-- Grain: one row per loan_id.
create schema if not exists staging;
create or replace table staging.stg_loans as
select
    loan_id::integer                                              as loan_id,
    account_id::integer                                           as account_id,
    loan_start::date                                              as loan_start_date,
    strftime(loan_start::date, '%Y-%m')                           as loan_start_month,
    (loan_start::date + to_months(duration_months::integer))::date as loan_end_date,
    amount::double                                                as loan_amount,
    duration_months::integer                                      as duration_months,
    monthly_payment::double                                       as monthly_payment,
    case when {{IS_FULL_DATA}} then status end                    as loan_status,
    case when {{IS_FULL_DATA}} then status_meaning end            as loan_status_meaning,
    loan_start::date <= date '{{REFERENCE_DATE}}'
        and date '{{REFERENCE_DATE}}' < (loan_start::date + to_months(duration_months::integer))::date
                                                                  as is_running,
    case when {{IS_FULL_DATA}} then defaulted = 1 end             as is_defaulted
from raw.loans
where loan_start::date <= date '{{REFERENCE_DATE}}';
