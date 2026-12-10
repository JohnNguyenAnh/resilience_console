-- Recurring payment instructions (an undated, end-of-data snapshot).
-- A blank purpose becomes 'other'. Grain: one row per order_id.
select
    order_id::integer                              as order_id,
    account_id::integer                            as account_id,
    to_bank,
    to_account,
    amount::double precision                       as monthly_amount,
    coalesce(nullif(trim(purpose), ''), 'other')   as purpose
from {{ source('raw', 'standing_orders') }}
where {{ is_full_data() }}  -- an undated end-of-data snapshot: unknown to an earlier (point-in-time) build
