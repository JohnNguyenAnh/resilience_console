-- Single transactions, for drill-downs on one account only.
-- Same-day rows are NOT in time order. Grain: one row per transaction_id.
-- Point-in-time: only transactions up to the build's reference date.
select
    transaction_id::bigint            as transaction_id,
    account_id::integer               as account_id,
    "date"::date                      as transaction_date,
    to_char("date"::date, 'YYYY-MM')  as month,
    direction,
    operation,
    coalesce(purpose, '')             as purpose,          -- blank = not labelled
    amount::double precision          as amount,           -- always positive
    signed_amount::double precision   as signed_amount,    -- + money in, - money out
    balance::double precision         as balance_after,
    partner_bank,
    partner_account
from {{ source('raw', 'transactions') }}
where "date"::date <= date '{{ var("reference_date") }}'
