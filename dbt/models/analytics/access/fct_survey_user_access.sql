WITH folders AS (

  SELECT
      folder_id
    , folder_name

  FROM {{ ref("base_survey_platform_folders") }}

), surveys AS (

  SELECT
      survey_id
    , folder_id
    , survey_name

  FROM {{ ref("base_survey_platform_surveys") }}

), permissions AS (

  SELECT
      resource_id
    , grantee_type
    , grantee_id

  FROM {{ ref("base_survey_platform_permissions") }}
  WHERE resource_type = 'folder'

), users AS (

  SELECT
      user_id
    , user_email

  FROM {{ ref("base_survey_platform_users") }}
  WHERE user_status = 'active'

), roles AS (

  SELECT
      role_id
    , role_name

  FROM {{ ref('base_survey_platform_roles') }}

), user_roles AS (

  SELECT
      user_id
    , role_id

  FROM {{ ref('base_survey_platform_user_roles') }}

), per_survey_user_permissions AS (

  SELECT
      {{ dbt_utils.generate_surrogate_key(['f.folder_id', 's.survey_id', 'COALESCE(u.user_id, uu.user_id)'])}} AS survey_user_folder_id
    , f.folder_id AS folder_id
    , s.survey_id AS survey_id
    , f.folder_name
    , s.survey_name
    , p.grantee_type
    , r.role_name -- NULL for user-scoped access
    , COALESCE(u.user_id, uu.user_id) AS user_id
    , COALESCE(u.user_email, uu.user_email) AS user_email

  FROM folders AS f                     -- Which folders exist on survey application?
    LEFT JOIN surveys AS s              -- What surveys does each folder contain?
      ON f.folder_id = s.folder_id
    LEFT JOIN permissions AS p          -- What surveys are access controlled (surveys WITHOUT access controls are NULL in the `grantee_type` field)?
      ON f.folder_id = p.resource_id
    /*
      Role grants: which roles can access access-controlled folders, and which users belong to those roles?
    */
    LEFT JOIN roles AS r                -- What roles can access a particular survey (only surveys that have role-scope access control)?
      ON p.grantee_id = r.role_id
      AND p.grantee_type = 'role'
    LEFT JOIN user_roles AS ur          -- What users belong to a particular role?
      ON p.grantee_id = ur.role_id
      AND p.grantee_type = 'role'
    LEFT JOIN users AS u                -- What are the email addresses of users from a particular role?
      ON ur.user_id = u.user_id
    /*
      User grants: which users can access access-controlled folders?
    */
    LEFT JOIN users AS uu               -- What users can access a particular survey (only surveys that have user-scope access control)?
      ON p.grantee_id = uu.user_id
      AND p.grantee_type = 'user'

), filter_permissions AS (
  SELECT
    *

  FROM per_survey_user_permissions
  WHERE survey_id IS NOT NULL -- Folders without surveys
    AND (
      grantee_type IS NULL    -- Keep surveys without access control
      OR user_id IS NOT NULL  -- Only keep grants with users
    )

), final AS (

  /*
    A user can be a member of multiple roles. Also, a user can have a direct
    grant and a role grant on a survey. In both cases, the user would appear
    multiple times as a grantee for a survey.

    Dedupe to ensure that each users survey grant only shows once
  */
  SELECT
    DISTINCT ON (survey_user_folder_id) fp.*

  FROM filter_permissions AS fp
  ORDER BY survey_user_folder_id, grantee_type, role_name

)

SELECT * FROM final
