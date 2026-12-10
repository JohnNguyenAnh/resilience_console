{#- SQL literal true when this build sees all the data (the default build), false for a point-in-time one.
    The same switch as {{IS_FULL_DATA}} in the DuckDB pipeline: facts only known at the end of the data
    (loan status, default, the standing-order snapshot) exist only in a full build. -#}
{% macro is_full_data() -%}
    {{ 'true' if var('last_data_month') == var('full_data_month') else 'false' }}
{%- endmacro %}
