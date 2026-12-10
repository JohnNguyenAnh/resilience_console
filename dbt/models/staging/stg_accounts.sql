-- One bank account. Grain: one row per account_id.
select
    account_id::integer     as account_id,
    district_id::integer    as branch_district_id,   -- branch where the account is held
    frequency               as statement_frequency,
    account_opened::date    as account_opened_date
from {{ source('raw', 'accounts') }}
where account_opened::date <= date '{{ var("reference_date") }}'  -- point-in-time: accounts opened later don't exist yet
