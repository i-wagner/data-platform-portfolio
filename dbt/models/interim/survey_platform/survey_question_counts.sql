WITH RECURSIVE surveys AS (

  SELECT
      survey_id
    , survey_schema

  FROM {{ ref("base_survey_platform_surveys") }}

), survey_elements AS (

  SELECT
      s.survey_id
    , e AS question_schema

  /*
   This is effectively an inner lateral join: if a survey has no pages, or pages
   with no elements, or elements is missing/null then `JSONB_ARRAY_ELEMENTS(...)`
   returns no rows, and the corresponding survey is dropped silently.
  */
  FROM surveys AS s
    , JSONB_ARRAY_ELEMENTS(s.survey_schema -> 'pages') AS p
    , JSONB_ARRAY_ELEMENTS(p -> 'elements') AS e

  UNION ALL

  SELECT
      se.survey_id
    , child AS question_schema

  FROM survey_elements AS se
    , JSONB_ARRAY_ELEMENTS(se.question_schema -> 'elements') AS child
  WHERE JSONB_TYPEOF(se.question_schema -> 'elements') = 'array'

), survey_questions AS (

  SELECT
      survey_id
    , question_schema ->> 'type' AS question_type
    , question_schema

  FROM survey_elements
  /*
   The recursive CTE `survey_elements` extracts `panel` questions as well as
   questions that are nested within a panel. Drop `panel` question and only
   retain what was nested in them to not inflate the question count later.
  */
  WHERE question_schema ->> 'type' NOT IN ('expression', 'html', 'panel', 'image', 'rich-text-display', 'pdfs')

), count_questions AS (

  SELECT
      survey_id
    , question_type
    , COUNT(*)
    /*
     The question types below are all multisection questions.
     E.g., `matrix` questions can have multiple rows, which each require a user input.
     For those types, treat each subsection as a question; subtract one to
     account for the question type itself (e.g., a `matrix` with three rows
     should count as three questions; without subtracting one, the question type
     `matrix` would count towards this, and the final count would be four.)
    */
      + COALESCE(
          SUM(
            CASE
              WHEN question_type = 'multiple-numeric-input' THEN JSONB_ARRAY_LENGTH(question_schema -> 'allocations') - 1
              WHEN question_type = 'matrix' THEN JSONB_ARRAY_LENGTH(question_schema -> 'rows') - 1
              WHEN question_type = 'multipletext' THEN JSONB_ARRAY_LENGTH(question_schema -> 'items') - 1
              ELSE 0
            END
          )
        , 0
      ) AS n_questions

  FROM survey_questions
  GROUP BY 1, 2

), final AS (

  SELECT
     {{ dbt_utils.generate_surrogate_key(['survey_id', 'question_type']) }} AS survey_question_type_id
    , *

  FROM count_questions

)

SELECT * FROM final
