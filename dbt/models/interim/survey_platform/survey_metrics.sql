WITH final AS (

  SELECT
      survey_id
    , SUM(n_questions) AS n_questions_total

  FROM {{ ref("survey_question_counts") }}
  GROUP BY 1

)

SELECT * FROM final
