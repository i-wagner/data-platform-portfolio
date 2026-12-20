WITH final AS (

  SELECT
      id AS folder_id
    , name AS folder_name

  FROM {{ source('raw_survey_platform', 'folders') }}

)

SELECT * FROM final
