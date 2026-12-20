# Legacy Surveyor migration

One-off copy of a legacy LimeSurvey MySQL database into PostgreSQL. The source
endpoint and account details are omitted; configure your own authorized source
and destination in the local environment file.

This is a **snapshot, not a sync**. The script copies selected tables once; it
does not keep the destination synchronized with later source changes.

## What is copied

Survey structure (needed to decode responses):

`lime_surveys`, `lime_surveys_languagesettings`, `lime_groups`, `lime_questions`,
`lime_answers`, `lime_labels`, `lime_labelsets`

Plus every `lime_survey_<sid>` response table.

## What is not copied

| Excluded | Reason |
|---|---|
| `lime_old_tokens_*`, `lime_tokens_*`, `*_bck`, `*__XX`, `*_new` | backups and leftovers |
| `lime_sessions`, `lime_failed_login_attempts`, `lime_expression_errors`, `lime_notifications` | runtime noise |
| `lime_users`, `lime_permissions`, `lime_user_groups`, `lime_user_in_groups` | admin accounts and ACLs |
| `lime_settings_global`, `lime_plugins`, `lime_plugin_settings`, `lime_templates`, `lime_boxes` | instance config and theming |
| `lime_conditions`, `lime_defaultvalues`, `lime_saved_control`, `lime_survey_links`, `lime_survey_url_parameters` | questionnaire mechanics, not results |
| `lime_participants`, `lime_participant_attribute*` | contains respondent PII — add deliberately if needed |
| `dash_migrations`, `materials_builds` | not LimeSurvey; another app sharing the database |
| `lime_survey_<sid>_timings` | pass `--timings` to include. Roughly doubles table count and runtime; no known consumer. |

## Verifying

`verify_migration.py` compares every table in `loaded_tables.json` against the
source: exact row counts and column counts on both sides.

```bash
# Open the authorized port-forwarding session for your source database.
uv run verify_migration.py
```

The verifier reports checked tables, empty source tables, and mismatches.

## Type mapping

dlt reflected the MySQL types and created the Postgres tables. What the source
types became:

| MySQL | PostgreSQL | Notes |
|---|---|---|---|
| `varchar(n)` | `character varying(n)` | length preserved |
| `text` | `character varying` (unbounded) | equivalent to `text` in PostgreSQL |
| `datetime` | `timestamp without time zone` | see zero-dates below |
| `decimal(p,s)` | `numeric(p,s)` | precision and scale preserved |
| `int` / `int unsigned` | `bigint` | widened without loss |
| `tinyint(1)` | `bigint` | **not** necessarily boolean; inspect values before filtering |
| `date` | `date` | unchanged |

Before reusing this loader with another source, check for `enum`, `set`, `blob`,
and `char` columns as well. The mappings above describe the types observed in
this example; a different source may need additional handling.

Zero-dates (`0000-00-00 00:00:00`) are values MySQL permits that PostgreSQL does
not. dlt may route them into a `__v_text` variant column when type conversion
fails. Inspect the affected field before deciding whether to ignore it or retry
with the SQLAlchemy backend.

Empty source tables may have no corresponding target table because dlt does not
create tables for zero-row resources. Compare source row counts as well as the
checkpoint when verifying a migration.

## Reading the data

Response tables are wide, one column per question, named by question code
(e.g. `_<sid>x<gid>x<qid>`). dlt lowercases identifiers and prefixes 
them with "_" if they start with a numeral during normalisation. The corresponding
identifier in MySQL has no "_" prefix and is all uppercase.

Question codes can be resolved in the following way:

| Question code | sid | gid | qid |
|---|---|---|---|
| `_<sid>x<gid>x<qid>` | `<sid>` | `<gid>` | `<qid>` |

The SQL below illustrates how to join responses to question metadata. The
angle-bracket tokens are placeholders, so this is not executable SQL:

```sql
WITH questions AS (

    SELECT
        sid
      , gid
      , qid
      , parent_qid
      , title
      , question
      , type

    FROM <target_schema>.lime_questions

), responses AS (

    -- Unpivot
    -- This is just an example, don't unpivot by hand, but write a dbt model for that
    SELECT
        response.id AS response_id
      , '<normalized_question_column>' AS warehouse_column
      , response."<response_column>"::text AS value

    FROM <target_schema>."<response_table>" AS response

    UNION ALL

    SELECT
        response.id AS response_id
      , '<another_normalized_question_column>' AS warehouse_column
      , response."<another_response_column>"::text AS value

    FROM <target_schema>."<response_table>" AS response

), columns AS (

    -- Top-level questions: sid X gid X qid
    SELECT
        q.sid
      , q.qid
      , q.title AS question_code
      , q.question AS question_text
      , NULL AS subquestion_text
      , q.type
      , q.sid || 'X' || q.gid || 'X' || q.qid AS source_column

    FROM questions AS q
    WHERE q.parent_qid = 0

    UNION ALL

    -- Sub-questions: parent's prefix + the sub-question's own title
    SELECT
          q.sid
        , q.qid
        , q.title
        , q.question
        , qq.question
        , q.type
        , q.sid || 'X' || q.gid || 'X' || q.qid || qq.title

    FROM questions AS q
    INNER JOIN questions AS qq 
      ON qq.parent_qid = q.qid
    WHERE q.parent_qid = 0

), columns_w_wh_column AS (

  SELECT
        *
      , '_' || LOWER(source_column) AS warehouse_column

  FROM columns

), final AS (

  SELECT
      r.response_id
    , cwwc.question_text
    , cwwc.question_code
    , cwwc.subquestion_text
    , cwwc.type
    , r.value
  
  FROM responses AS r
  LEFT JOIN columns_w_wh_column AS cwwc
    ON cwwc.warehouse_column = r.warehouse_column

)

SELECT * FROM final
```

> [!NOTE]
> The SQL block illustrates the mapping logic. Use a dbt model for real
> transformations rather than hand-writing a pivot for each response table.

> [!NOTE]
> The ingested data is a faithful replica of the source data. No processing was done after ingestion.

> [!WARNING]
> dlt can create a `__v_text` variant when a value does not fit the inferred
> type. MySQL zero-dates are one possible cause. Inspect the affected field
> before ignoring the variant.

> [!WARNING]
> `lime_surveys.is_template` is a `bigint` holding 0/1, not a boolean —
> filter with `is_template = 1`, not `IS TRUE`. Likewise `sid` is `bigint`.

## Prerequisites

- Authorized access to the source and destination databases
- A port-forwarding session if the source is not directly reachable
- `uv`

## How to run

Run the commands from this directory. Set the source and destination connection
values in `.env`; keep that file out of Git.

```bash
# Copy the local environment template and set authorized database connections.
cp .env.example .env

# Run the migration
uv run load_limesurvey.py --dry-run # Plan, estimate size, check PostgreSQL column limit
uv run load_limesurvey.py           # Extract and load the selected tables
```

The script reads `LEGACY_MYSQL_URL` and `LEGACY_MYSQL_SCHEMA` for the source,
and `DESTINATION__POSTGRES__CREDENTIALS` and `WAREHOUSE_TARGET_SCHEMA` for the
destination. Keep connection values in the ignored `.env` file.

> [!TIP]
> The migration script writes `loaded_tables.json` after each successful table.
> Rerun the command to continue after an interruption. Delete the file only when
> you deliberately want to start over.

> [!WARNING]
> Make sure that the environment variable `SCHEMA__NAMING=sql_ci_v1` is set, 
> otherwise dlt will add additional "_" between blocks in column identifiers

## Results

The script reports selected tables, empty tables, estimated size, and failures.
Empty surveys are absent from the warehouse by design because dlt does not
create tables for zero-row resources. The checkpoint records successful tables
so the run can resume or failures can be retried selectively.

## Development notes

This is a one-off script that is intended to run once. To keep it lean, no 
dedicated environment was created for the migration; instead, dependencies are
encoded in a metadata block at the top, following PEP 723.

Common dev tasks can be run the following way:

```bash
# Formatter
uvx black load_limesurvey.py

# Run the test suite
uv run --with pytest --with-requirements load_limesurvey.py pytest
```

Dependencies can be added/removed similar to how this is done in a regular `uv` 
project:

```bash
# Add a dependency
uv add --script load_limesurvey.py "dlt[postgres,sql_database]"

# Remove a dependency
uv remove --script load_limesurvey.py "dlt[postgres,sql_database]"

# Write lockfile
uv lock --script load_limesurvey.py
```

## Known issues

- **Bulk loads need database capacity.** Monitor memory, CPU, and storage while
loading. Increase target capacity for a large one-off migration rather than
running it alongside production workloads on a small shared instance.
- **dlt creates no table for a source table with zero rows.** Such a table can
still appear in `loaded_tables.json`; compare with source row counts.
- **Backend tradeoff:** PyArrow writes Parquet and bulk-loads it, so it is the
faster option. SQLAlchemy can handle exceptional types such as MySQL zero-dates,
but is slower and best used for selected retries.
- **MySQL zero-dates** (`0000-00-00 00:00:00`) can fail PyArrow conversion.
Retry affected tables with `--backend sqlalchemy --only <table>` and verify how
the value was represented in PostgreSQL.
- **Postgres caps tables at 1600 columns.** Surveys with large matrix questions
exceed this. `--dry-run` reports them; `--skip-oversized` copies everything
else. Those surveys need unpivoting or splitting to land at all.
- Failures are collected and printed at the end with a ready-made `--only` retry
command; one bad table does not end the run.
