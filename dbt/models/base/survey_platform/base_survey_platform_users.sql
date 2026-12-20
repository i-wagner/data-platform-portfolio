WITH final AS (

  SELECT
      id AS user_id
    , email AS user_email
    , status AS user_status

  FROM {{ source('raw_survey_platform', 'users') }}

)

SELECT * FROM final
