-- One row: the cutoff this warehouse was built as of. DuckDB: written by tangerine.pipeline.write_build_info.
-- as_of_month is the dbt var last_data_month (2025-12 for the full build); built_at is when dbt built the table.
-- built_at is the database session's local time, UTC in the postgres image; it is not compared with DuckDB.
select
    '{{ var("last_data_month") }}'::text  as as_of_month,
    localtimestamp                        as built_at
