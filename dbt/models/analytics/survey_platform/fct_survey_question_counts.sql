WITH final AS (

  SELECT * FROM {{ ref("survey_question_counts") }}

)

SELECT * FROM final
