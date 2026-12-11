{#-
  The judges' runway formula from Tangerine/README.md, written once (DuckDB: sql/20_marts/01_macro_judge_runway.sql).

      buffer_left = buffer - one_off_cost
      gap         = spending_after_shock - income_after_shock
      buffer_left <= 0 -> 0
      gap <= 0         -> NULL   ("no shortfall (120+)")
      otherwise        -> min(buffer_left / gap, 120), rounded to 1 decimal

  Rounding: Postgres has no round(double, n), so the value is cast to numeric and rounded half away from
  zero. The cast reads the double as its shortest decimal (1.1499999999999999 -> 1.15 -> 1.2), while DuckDB
  rounds the binary value (-> 1.1). So a runway sitting exactly on a .x5 decimal can differ by one 0.1 step
  between the backends; the parity tests allow exactly that and list every account where it happens.
-#}
{% macro judge_runway(buffer_left, gap) -%}
    (case
        when ({{ buffer_left }}) <= 0 then 0.0::double precision
        when ({{ gap }}) <= 0 then null::double precision
        else round((least(({{ buffer_left }}) / ({{ gap }}), 120.0))::numeric, 1)::double precision
    end)
{%- endmacro %}

{#- Same, but "no shortfall" is the 120-month cap instead of NULL, so it can be averaged, ranked or bucketed. -#}
{% macro judge_runway_or_cap(buffer_left, gap) -%}
    coalesce({{ judge_runway(buffer_left, gap) }}, 120.0::double precision)
{%- endmacro %}
