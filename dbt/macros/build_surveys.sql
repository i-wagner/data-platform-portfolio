/*
Generates one wide table per survey over `base_survey_platform_answers`. The output
of this macro mirrors the CSV export from the source survey application.

Each survey has a different set of columns, known only at runtime, so this
cannot be a dbt model. Run after the models it reads:

  dbt run-operation build_surveys
  dbt run-operation build_surveys --args '{target_schema: research}'

Surveys that cannot be built are listed in `survey_table_catalogue` with
`is_buildable` false.
*/
{% macro build_surveys(target_schema='research', force=false) %}

  {% if not execute %}
    {% do return(none) %}
  {% endif %}

  {% do run_query("CREATE SCHEMA IF NOT EXISTS " ~ target_schema) %}

  {# Create state table: tracks which tables changed between macro runs #}
  {% set state = target_schema ~ ".survey_view_builds" %}
  {% do run_query(
    "CREATE TABLE IF NOT EXISTS " ~ state ~ " ("
    ~ "table_name TEXT PRIMARY KEY"
    ~ ", built_load_id TEXT NOT NULL"
    ~ ", built_at TIMESTAMPTZ NOT NULL DEFAULT NOW())"
  ) %}

  {% if force %}
    {% do run_query("TRUNCATE " ~ state) %}
  {% endif %}

  {# Floor for the staleness scan, inlined as a literal so the planner uses the
    `load_id` index rather. #}
  {% set global_max = run_query(
    "SELECT COALESCE(MAX(load_id), '') AS m FROM " ~ ref('base_survey_platform_answers')
  ).columns[0][0] %}
  {% set floor = run_query(
    "SELECT COALESCE(MIN(built_load_id), '') AS f FROM " ~ state
  ).columns[0][0] %}

  {% set surveys = run_query(
    "WITH changed AS ("
    ~ " SELECT survey_id, MAX(load_id) AS max_load_id"
    ~ " FROM " ~ ref('base_survey_platform_answers')
    ~ " WHERE load_id > " ~ dbt.string_literal(floor)
    ~ " GROUP BY 1)"
    ~ " SELECT c.survey_id, c.table_name, c.n_columns, ch.max_load_id"
    ~ " FROM " ~ ref('survey_table_catalogue') ~ " AS c"
    ~ " LEFT JOIN changed AS ch ON ch.survey_id = c.survey_id"
    ~ " LEFT JOIN " ~ state ~ " AS b ON b.table_name = c.table_name"
    ~ " WHERE c.is_buildable"
    ~ " AND (b.table_name IS NULL OR ch.max_load_id > b.built_load_id)"
    ~ " ORDER BY c.table_name"
  ) %}

  {% set skipped = run_query(
    "SELECT COUNT(*) AS n FROM " ~ ref('survey_table_catalogue') ~ " WHERE NOT is_buildable"
  ) %}

  {% set all_cols = run_query(
    "SELECT survey_id, column_name, view_column_name FROM " ~ ref('survey_columns')
    ~ " ORDER BY survey_id, column_index"
  ) %}

  {% set cols_by_survey = {} %}
  {% for c in all_cols.rows %}
    {% do cols_by_survey.setdefault(c['survey_id'], []).append(c) %}
  {% endfor %}

  {# Build tables #}
  {% for s in surveys.rows %}

    {# Building the SELECT list for the pivot #}
    {% set projections = [] %}
    {% for c in cols_by_survey.get(s['survey_id'], []) %}
      {% do projections.append(
        "MAX(CASE WHEN column_name = " ~ dbt.string_literal(dbt.escape_single_quotes(c['column_name']))
        ~ " THEN column_value END) AS " ~ adapter.quote(c['view_column_name'])
      ) %}
    {% endfor %}

    {% set relation = target_schema ~ "." ~ adapter.quote(s['table_name']) %}

    {#
     DROP + CREATE rather than CREATE OR REPLACE: the latter rejects any change
     to the column list, and column sets shift whenever a survey is edited.
    #}
    {% do run_query(
        "DROP TABLE IF EXISTS " ~ relation ~ "; "
        ~ "CREATE TABLE " ~ relation ~ " AS SELECT result_id, "
        ~ projections | join(", ")
        ~ " FROM " ~ ref('base_survey_platform_answers')
        ~ " WHERE survey_id = " ~ dbt.string_literal(dbt.escape_single_quotes(s['survey_id']))
        ~ " GROUP BY result_id; "
        ~ "INSERT INTO " ~ state ~ " (table_name, built_load_id, built_at) VALUES ("
        ~ dbt.string_literal(s['table_name']) ~ ", "
        ~ dbt.string_literal(s['max_load_id'] or global_max) ~ ", NOW())"
        ~ " ON CONFLICT (table_name) DO UPDATE SET"
        ~ " built_load_id = EXCLUDED.built_load_id, built_at = EXCLUDED.built_at"
    ) %}

    {% do log("built " ~ relation ~ " (" ~ s['n_columns'] ~ " columns)", info=True) %}

  {% endfor %}

  {# Drop orphaned views (e.g., survey that grew beyond Postgres column limit) #}
  {% set all_buildable = run_query(
    "SELECT table_name FROM " ~ ref('survey_table_catalogue') ~ " WHERE is_buildable"
  ) %}
  {% set expected = all_buildable.rows | map(attribute='table_name') | list %}
  {% set existing = run_query(
    "SELECT table_name FROM information_schema.tables"
    ~ " WHERE table_schema = " ~ dbt.string_literal(target_schema)
    ~ " AND table_type = 'BASE TABLE'"
    ~ " AND table_name ~ '^survey_[0-9a-f]{32}$'"
  ) %}
  {% for v in existing.rows %}
    {% if v['table_name'] not in expected %}
      {% do run_query("DROP TABLE IF EXISTS " ~ target_schema ~ "." ~ adapter.quote(v['table_name'])) %}
      {% do run_query("DELETE FROM " ~ state ~ " WHERE table_name = " ~ dbt.string_literal(v['table_name'])) %}
      {% do log("dropped stale " ~ v['table_name'], info=True) %}
    {% endif %}
  {% endfor %}

  {% do log(
    "built " ~ surveys.rows | length ~ " views, skipped "
    ~ skipped.rows[0]['n'] ~ " unbuildable surveys", info=True
  ) %}

{% endmacro %}
