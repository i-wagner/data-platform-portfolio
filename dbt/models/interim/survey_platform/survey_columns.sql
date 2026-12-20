WITH answers AS (

  SELECT * FROM {{ ref("base_survey_platform_answers") }}

), column_order AS (

  SELECT
      survey_id
    , column_name
    , MIN(answer_group) AS answer_group
    , MIN(position) AS position

  FROM answers
  GROUP BY 1, 2

), ordered AS (

  SELECT
      *
    /*
     Mirrors SurveyCsv.order_columns in the app. Base columns first in a fixed
     order, then per-page interview times numerically, then the rest by position.
    */
    , ARRAY_POSITION(
        ARRAY[
          'status', 'rid', 'pid', 'risn', 'supname', 'ip_address', 'qrid'
        , 'start_date', 'submitted_at', 'current_page', 'interview_time'
        ]
      , column_name
      ) AS base_index
      /*
       Interview times are recorded for page numbers; this regex extracts the
       page number of the corresponding interview time. Some interview times
       have a timestamp suffix, so cast to BIGINT to avoid overflow; those are
       just ordered at the end of the sequence
      */
    , CASE
        WHEN column_name LIKE '%interview\_time' AND column_name != 'interview_time'
          THEN NULLIF(SUBSTRING(column_name FROM '\d+'), '')::BIGINT
      END AS page_number

  FROM column_order

), indexed AS (

  SELECT
      *
    , ROW_NUMBER() OVER (
        PARTITION BY survey_id
        /*
         Base column come first, then interview times, then rest.
        */
        ORDER BY
          CASE
            WHEN base_index IS NOT NULL THEN 0
            WHEN column_name LIKE '%interview\_time' THEN 1
            ELSE 2
          END
        , base_index
        , page_number
        , position
        /*
         Order by byte order. Required to get the same column order, as returned
         by the CSV export from the survey application Rails app.
        */
        , column_name COLLATE "C"
      ) AS column_index

  FROM ordered

), normalised AS (

  SELECT
      *
    /*
     `column_name` will be used as a field identifier, when creating flattened
     tables of surveys in `answers`. Postgres silently truncates identifiers at
     63 bytes, so two long keys can collide and one column would overwrite the
     other. Normalise explicitly. Empty column names are stored as "unnamed"
    */
    , COALESCE(
        NULLIF(LEFT(REGEXP_REPLACE(LOWER(column_name), '[^a-z0-9_]+', '_', 'g'), 58), '')
      , 'unnamed'
      ) AS column_stem

  FROM indexed

), renamed AS (

  SELECT
      survey_id
    , column_name
    -- Deduplicate column names by appending a numeric to the end.
    , CASE
        WHEN COUNT(*) OVER (PARTITION BY survey_id, column_stem) > 1
          THEN column_stem || '_' || ROW_NUMBER()
          OVER (PARTITION BY survey_id, column_stem ORDER BY column_index)
        ELSE column_stem
      END AS view_column_name
    , answer_group
    , position
    , column_index

  FROM normalised

), final AS (

  SELECT
      {{ dbt_utils.generate_surrogate_key(['survey_id', 'column_name']) }} AS survey_column_id
    , survey_id
    /* The key as it appears in `base_survey_platform_answers`; matched on. */
    , column_name
    /* The normalised, deduplicated identifier used in the survey's view. */
    , view_column_name
    , answer_group
    , position
    , column_index

  FROM renamed

)

SELECT * FROM final
