-- Raw tables have the row counts stated in the official brief.
-- DuckDB: sql/90_quality/09_raw_row_counts.sql (raw.<table> -> source('raw', ...); Postgres needs the subquery alias).
select * from (
    select 'monthly_summary' as t, (select count(*) from {{ source('raw', 'monthly_summary') }}) as n, 185326 as expected union all
    select 'transactions',    (select count(*) from {{ source('raw', 'transactions') }}),    1056320 union all
    select 'accounts',        (select count(*) from {{ source('raw', 'accounts') }}),        4500 union all
    select 'clients',         (select count(*) from {{ source('raw', 'clients') }}),         5369 union all
    select 'dispositions',    (select count(*) from {{ source('raw', 'dispositions') }}),    5369 union all
    select 'cards',           (select count(*) from {{ source('raw', 'cards') }}),           892 union all
    select 'loans',           (select count(*) from {{ source('raw', 'loans') }}),           682 union all
    select 'standing_orders', (select count(*) from {{ source('raw', 'standing_orders') }}), 6471 union all
    select 'districts',       (select count(*) from {{ source('raw', 'districts') }}),       77
) as counts
where n <> expected
