-- The best card each account holds (gold > classic > junior).
-- Grain: one row per account_id that has at least one card.
-- DuckDB uses arg_max(); Postgres picks the row with DISTINCT ON. Ties on rank (none in the data today)
-- resolve to the most recently issued card, so the result is deterministic.
with cards as (
    select
        d.account_id,
        c.card_type,
        c.issued::date as card_issued_date,
        case c.card_type when 'gold' then 3 when 'classic' then 2 when 'junior' then 1 else 0 end as card_rank,
        count(*) over (partition by d.account_id) as n_cards
    from {{ source('raw', 'cards') }} c
    join {{ ref('stg_dispositions') }} d on d.disposition_id = c.disposition_id
    where c.issued::date <= date '{{ var("reference_date") }}'   -- point-in-time: cards issued later don't exist yet
)
select distinct on (account_id)
    account_id,
    card_type         as best_card_type,
    card_issued_date  as best_card_issued_date,
    n_cards
from cards
order by account_id, card_rank desc, card_issued_date desc
