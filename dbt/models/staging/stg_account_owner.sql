-- The owner of each account, with their gender and age.
-- Grain: one row per account_id (a test enforces exactly one owner per account).
select
    d.account_id,
    d.client_id           as owner_client_id,
    c.gender              as owner_gender,
    c.age_years           as owner_age_years,
    c.home_district_id    as owner_home_district_id
from {{ ref('stg_dispositions') }} d
join {{ ref('stg_clients') }} c using (client_id)
where d.role = 'owner'
