WITH final AS (

  SELECT
      id AS survey_id
    , folder_id
    , name AS survey_name
    , description AS survey_description
    , countries AS survey_countries
    , status AS survey_status
    , data AS survey_schema
    , COALESCE(JSONB_ARRAY_LENGTH(data -> 'pages'), 0) AS n_survey_pages
    , created_at AS survey_created_at

  FROM {{ source('raw_survey_platform', 'surveys') }}
  WHERE deleted_at IS NULL

)

SELECT * FROM final
