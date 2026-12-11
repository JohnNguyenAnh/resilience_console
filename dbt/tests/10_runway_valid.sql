-- Every judge runway is NULL (no shortfall) or between 0 and 120, and every profiled account has runways
-- (all 4,500 in the full-data build).
-- DuckDB: sql/90_quality/10_runway_valid.sql ({{IS_FULL_DATA}} -> the is_full_data() macro).
select account_id from {{ ref('mart_shock_runways') }}
where not (coalesce(runway_no_shock, 0) between 0 and 120
       and coalesce(runway_job_loss_ei55, 0) between 0 and 120
       and coalesce(runway_bills_up_15, 0) between 0 and 120
       and coalesce(runway_furnace_1_month, 0) between 0 and 120
       and coalesce(runway_job_loss_plus_bills, 0) between 0 and 120)
   or (select count(*) from {{ ref('mart_shock_runways') }}) <> (select count(*) from {{ ref('mart_customer_profile') }})
   or ({{ is_full_data() }} and (select count(*) from {{ ref('mart_shock_runways') }}) <> 4500)
