# Survey data ingestion and transformation

**Client tag:** _example_ · **Schedule:** configured in code

## What it does

Loads the source application's PostgreSQL tables into the warehouse with dlt, then models
them with dbt.

The pipeline has two stages, which are combined to one asset graph in Dagster:

| Stage | Component | Assets |
|---|---|---|
| Ingestion | `dagster_dlt.DltLoadCollectionComponent` | `raw_survey_platform/<table>` for survey application tables |
| Transformation | `dagster_dbt.DbtProjectComponent` | one asset per dbt model |


## Definitions

| Kind | Name |
|---|---|
| Component | `defs/ingest/survey_platform/defs.yaml` (dlt) |
| Component | `defs/transform/defs.yaml` (dbt) |
| Job | `survey_platform_ingest` — selection `group:ingestion` |
| Schedule | `survey_platform_ingest_schedule` — daily, RUNNING in code |
| Sensor | `transformation_automation_sensor` — RUNNING in code |

## How it's triggered

1. The scheduler launches `survey_platform_ingest` at the defined cadence, which
materializes survey application assets.
2. The AssetDaemon evaluates `transformation_automation_sensor` and finds
`AutomationCondition.eager()` satisfied for the dbt assets.
3. It launches a **second run** covering every dbt model.

### Failure behaviour

- **A failed load runs no dbt at all.** `dagster-dlt` calls
`load_info.raise_on_failed_jobs()` before yielding any materialization, so a
failure leaves all `raw_survey_platform/*` assets un-updated and `eager()` is never
satisfied. Note that dlt may still have written some tables to Postgres,
the warehouse can be partially refreshed while Dagster records nothing.
- **Subset runs can produce a mixed downstream model.** Materializing one load
by hand updates its base model, and `eager()` then rebuilds any downstream model
even though its other inputs are stale.

## Configuration

Required environment variables, all already populated by `entrypoint.sh` from
AWS Secrets Manager:

- `SOURCES__LOADS__CREDENTIALS__*`: the source PostgreSQL database that dlt reads from
(`SRC_SURVEY_PLATFORM_SECRET_NAME`)
- `DESTINATION__POSTGRES__CREDENTIALS__*`: the warehouse dlt writes to and dbt
models into (`DEST_SECRET_NAME`)

dbt has no secrets of its own. `dbt/profiles/profiles.yml` reuses the same
`DESTINATION__POSTGRES__CREDENTIALS__*` variables, and has two targets:

| Target | When | Notes |
|---|---|---|
| `prod` | default | Reads the env vars above; fails loudly if any is unset |
| `build` | `DBT_TARGET=build` | Hardcoded placeholders, never connects. Used by `dbt parse` at image build and by `dg check defs` |

## Known limitations

- **dbt pins live in two pyprojects.** `tests/test_dbt_version_pins.py` guards the
declared ranges; patch versions may still differ between `dbt/uv.lock` and
`dagster/survey_platform/uv.lock`. `require-dbt-version` in `dbt_project.yml` fails
the image build on real drift.
