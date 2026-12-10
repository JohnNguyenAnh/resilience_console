-- staging.stg_clients — one person. Age is measured on the build's reference date (the last day of its cutoff
-- month; 2025-12-31 for the full build).
-- Grain: one row per client_id.
create schema if not exists staging;
create or replace table staging.stg_clients as
select
    client_id::integer      as client_id,
    gender,
    birth_date::date        as birth_date,
    district_id::integer    as home_district_id,
    date_part('year', age(date '{{REFERENCE_DATE}}', birth_date::date))::integer as age_years
from raw.clients;
