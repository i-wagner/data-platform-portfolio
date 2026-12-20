WITH surveys AS (

  SELECT
      survey_id
    , folder_id
    , survey_name
    , survey_description
    , survey_countries
    , survey_status
    , n_survey_pages
    , survey_created_at

  FROM {{ ref("base_survey_platform_surveys") }}

), survey_metrics AS (

  SELECT
      survey_id
    , n_questions_total

  FROM {{ ref("survey_metrics") }}

), final AS (

  SELECT
      s.survey_id
    , s.folder_id
    , s.survey_name
    , s.survey_description
    , s.survey_countries
    , s.survey_status
    , s.n_survey_pages
    , COALESCE(qc.n_questions_total, 0) AS n_questions_total
    , s.survey_created_at

  FROM surveys AS s
    LEFT JOIN survey_metrics AS qc
      ON s.survey_id = qc.survey_id

)

SELECT * FROM final
