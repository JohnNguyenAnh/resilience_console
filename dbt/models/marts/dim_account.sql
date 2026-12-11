-- Who the account belongs to, its branch, card and loan (star-schema dimension).
-- DuckDB: sql/20_marts/03_dim_account.sql. Grain: one row per account_id (4,500 rows).
select
    a.account_id,
    a.branch_district_id,
    d.region                                    as branch_region,
    a.account_opened_date,
    a.statement_frequency,
    o.owner_client_id,
    o.owner_gender,
    o.owner_age_years,
    (select count(*) from {{ ref('stg_dispositions') }} x where x.account_id = a.account_id) as n_account_users,
    c.account_id is not null                    as has_card,
    coalesce(c.best_card_type, 'none')          as best_card_type,
    l.account_id is not null                    as has_loan,
    l.loan_id,
    l.loan_status,
    l.loan_status_meaning,
    l.loan_amount,
    l.monthly_payment                           as loan_monthly_payment,
    l.loan_start_date,
    l.loan_end_date,
    l.is_running                                as loan_is_running,
    l.is_defaulted                              as loan_is_defaulted
from {{ ref('stg_accounts') }} a
left join {{ ref('stg_districts') }} d       on d.district_id = a.branch_district_id
left join {{ ref('stg_account_owner') }} o   on o.account_id = a.account_id
left join {{ ref('stg_cards') }} c           on c.account_id = a.account_id
left join {{ ref('stg_loans') }} l           on l.account_id = a.account_id
