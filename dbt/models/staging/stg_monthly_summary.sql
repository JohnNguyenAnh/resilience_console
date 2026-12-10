-- One account in one month. ALL judge numbers come from this table.
-- Source columns keep their official names; we only add helper columns at the end.
-- Quiet months (all zeros) are kept on purpose: the judge medians include them.
-- Grain: one row per (account_id, month). Point-in-time: only months up to the build's cutoff.
select
    account_id::integer                                   as account_id,
    month,                                                -- 'YYYY-MM' text
    to_date(month || '-01', 'YYYY-MM-DD')                 as month_date,
    money_in, money_out,
    cash_deposits, transfers_in, pension_in, interest_in,
    household_bills, insurance, loan_payments, bank_fees,
    cash_withdrawals_genuine, card_withdrawals, transfers_out_other,
    month_end_balance, min_balance, avg_daily_balance,
    days_below_zero::integer                              as days_below_zero,  -- raw keeps the file's "n.0"
    household_bills + insurance + loan_payments                        as fixed_costs,
    cash_withdrawals_genuine + card_withdrawals + transfers_out_other  as discretionary_spending,
    money_in - money_out                                               as net_cash_flow
from {{ source('raw', 'monthly_summary') }}
where month <= '{{ var("last_data_month") }}'
