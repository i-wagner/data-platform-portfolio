WITH flatten AS (

  SELECT
      survey_id
    , COALESCE(country, 'Not provided') AS country

  FROM {{ ref('dim_surveys') }}
    LEFT JOIN LATERAL JSONB_ARRAY_ELEMENTS_TEXT(survey_countries) AS country
      ON TRUE

), final AS (

  SELECT
      {{ dbt_utils.generate_surrogate_key(['survey_id', 'country']) }} AS survey_country_id
    , *

  FROM flatten

)

SELECT * FROM final
