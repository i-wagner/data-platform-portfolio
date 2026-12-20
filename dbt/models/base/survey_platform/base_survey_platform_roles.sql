WITH final AS (

  SELECT
      id AS role_id
    , name AS role_name

  FROM {{ source('raw_survey_platform', 'roles') }}

)

SELECT * FROM final
