-- The median across accounts, per month before the first overdraft.
-- DuckDB: sql/20_marts/09_mart_balance_slide.sql (second table).
-- Grain: one row per months_before_first_overdraft (1-12).
-- Port note: median -> percentile_cont(0.5) (interpolates on an even count, like DuckDB; tests/test_medians.py).
select
    months_before_first_overdraft,
    count(*)                                                                as accounts,
    percentile_cont(0.5) within group (order by balance_vs_12m_peak)        as median_balance_vs_12m_peak,
    avg(balance_vs_12m_peak)                                                as mean_balance_vs_12m_peak
from {{ ref('mart_balance_slide') }}
group by months_before_first_overdraft
