-- Region facts for each district (star-schema dimension). DuckDB: sql/20_marts/02_dim_district.sql
-- Grain: one row per district_id.
select * from {{ ref('stg_districts') }}
