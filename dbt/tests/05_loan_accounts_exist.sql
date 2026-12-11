-- Every loan belongs to a known account, and no account has two loans.
-- DuckDB: sql/90_quality/05_loan_accounts_exist.sql
select l.account_id, 'unknown account' as problem
from {{ ref('stg_loans') }} l
where not exists (select 1 from {{ ref('stg_accounts') }} a where a.account_id = l.account_id)
union all
select account_id, 'more than one loan' from {{ ref('stg_loans') }} group by account_id having count(*) > 1
