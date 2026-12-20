WITH surveys AS (

  SELECT
      survey_id
    , survey_name

  FROM {{ ref("base_survey_platform_surveys") }}

), survey_columns AS (

  SELECT
    survey_id

  FROM {{ ref("survey_columns") }}

), column_counts AS (

  SELECT
      survey_id
    , COUNT(*) AS n_columns

  FROM survey_columns
  GROUP BY 1

), final AS (

  SELECT
      s.survey_id
    , s.survey_name
    , 'survey_' || REPLACE(s.survey_id::TEXT, '-', '') AS table_name
    , COALESCE(c.n_columns, 0) AS n_columns
    /*
     Postgres caps at 1_600 columns, +1 for `result_id`.
     `is_buildable` is deliberate and can be extended with other conditions
    */
    , COALESCE(c.n_columns, 0) + 1 > 1600 AS exceeds_column_limit
    , COALESCE(c.n_columns, 0) BETWEEN 1 AND 1599 AS is_buildable

  FROM surveys AS s
    LEFT JOIN column_counts AS c
      ON s.survey_id = c.survey_id

)

SELECT * FROM final
