WITH final AS (

  SELECT
      {{ dbt_utils.generate_surrogate_key(['user_id', 'role_id']) }} AS user_role_id
    , user_id
    , role_id

  FROM {{ source('raw_survey_platform', 'user_roles') }}

)

SELECT * FROM final
