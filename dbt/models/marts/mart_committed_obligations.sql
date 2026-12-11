-- Money already promised away every month by standing orders. DuckDB: sql/20_marts/10_mart_committed_obligations.sql.
-- standing_orders.csv is an undated end-of-data snapshot, so this is "what is committed today".
-- Grain: one row per account_id (4,500 rows; accounts with no standing orders have zeros).
-- 'other' standing orders are counted but not committed (unknown purpose).
with so as (
    select
        account_id,
        sum(monthly_amount) filter (where purpose = 'household bills') as standing_order_household_bills,
        sum(monthly_amount) filter (where purpose = 'insurance')       as standing_order_insurance,
        sum(monthly_amount) filter (where purpose = 'leasing')         as standing_order_leasing,
        sum(monthly_amount) filter (where purpose = 'loan payment')    as standing_order_loan_payment,
        sum(monthly_amount) filter (where purpose = 'other')           as standing_order_other,
        count(*)                                                       as n_standing_orders
    from {{ ref('stg_standing_orders') }}
    group by account_id
)

select
    p.account_id,
    p.typical_income,
    coalesce(so.n_standing_orders, 0)                 as n_standing_orders,
    coalesce(so.standing_order_household_bills, 0)    as standing_order_household_bills,
    coalesce(so.standing_order_insurance, 0)          as standing_order_insurance,
    coalesce(so.standing_order_leasing, 0)            as standing_order_leasing,
    coalesce(so.standing_order_loan_payment, 0)       as standing_order_loan_payment,
    coalesce(so.standing_order_other, 0)              as standing_order_other,
    coalesce(so.standing_order_household_bills, 0) + coalesce(so.standing_order_insurance, 0)
      + coalesce(so.standing_order_leasing, 0) + coalesce(so.standing_order_loan_payment, 0)
                                                      as committed_monthly_obligations,
    (coalesce(so.standing_order_household_bills, 0) + coalesce(so.standing_order_insurance, 0)
      + coalesce(so.standing_order_leasing, 0) + coalesce(so.standing_order_loan_payment, 0))
      / nullif(p.typical_income, 0)                   as committed_share_of_income
from {{ ref('mart_customer_profile') }} p
left join so on so.account_id = p.account_id
