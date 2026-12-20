{{ config(
    materialized = 'incremental',
    unique_key = ['result_id', 'column_name'],
    on_schema_change='fail',
    incremental_strategy = 'merge',
    indexes = [
      {'columns': ['survey_id']},
      {'columns': ['result_id', 'column_name'], 'unique': True},
      {'columns': ['load_id']},
    ],
) }}

WITH final AS (

  SELECT
      id AS answer_id
    , result_id
    , survey_id
    , answer_group
    , column_key AS column_name
    , value AS column_value
    , value_locales AS column_value_locales
    , position
    , _dlt_load_id AS load_id

  FROM {{ source('raw_survey_platform', 'answers') }}
  {% if is_incremental() %}
    /*
     Using `load_id` instead of `updated_at`: the source writes `updated_at`
     at the start of a transaction, but the row only becomes visible when its
     transaction commits. If two flattens overlap, the one with the earlier
     `updated_at` can commit last and get missed by that night's load. dlt
     catches it the next night, but by then this model has already loaded rows
     with a higher `updated_at`, so it never selects it.

     NOTE that precalculating `max_load` is essential for the planner to
     optimize the query; otherwise Postgres does not have a value for the
     watermark and defaults to a slow sequential scan of the entire ~33 mio.
     rows table, instead of only scanning the fresh dlt load.
    */
    {%- set max_load_query %}
      SELECT COALESCE(MAX(load_id), '') FROM {{ this }}
    {%- endset %}
    {%- set max_load = run_query(max_load_query).columns[0][0] %}
    WHERE _dlt_load_id > {{ dbt.string_literal(max_load) }}
  {% endif %}

)

SELECT * FROM final
