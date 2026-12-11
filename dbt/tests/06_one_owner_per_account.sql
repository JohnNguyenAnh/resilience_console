-- Exactly one owner per account.
-- DuckDB: sql/90_quality/06_one_owner_per_account.sql
select a.account_id, count(o.account_id) as owners
from {{ ref('stg_accounts') }} a
left join {{ ref('stg_dispositions') }} o on o.account_id = a.account_id and o.role = 'owner'
group by a.account_id
having count(o.account_id) <> 1
