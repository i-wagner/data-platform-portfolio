WITH final AS (

  SELECT
      id AS permission_id
    , resource_id
    , LOWER(resource_type) AS resource_type
    , LOWER(grantee_type) AS grantee_type
    , grantee_id

  FROM {{ source('raw_survey_platform', 'permissions') }}

)

SELECT * FROM final
