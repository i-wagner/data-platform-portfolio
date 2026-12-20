# Surveyor user code

Dagster user code deployment for Surveyor. Contains pipeline definitions (assets, sensors, resources) that run inside an isolated container, separate from the Dagster webserver and daemon.

## Project structure

```
survey_platform/
├── survey_platform.Dockerfile # Builds the user code image
├── pyproject.toml            # Python dependencies
├── uv.lock                   # Locked dependency versions
├── .dockerignore
└── src/
    ├── definitions.py        # Dagster entry point
    └── defs/
        └── ...               # Assets, sensors, resources
```

## How it works

The user code server runs as a gRPC service on port 4000. The Dagster webserver and daemon connect to it to load definitions, launch runs, and evaluate sensors/schedules. Each run is executed in its own Docker container (via `DockerRunLauncher`), using the same image.

This separation means:

- User code dependencies don't conflict with Dagster core dependencies
- Code can be updated independently of the Dagster infrastructure
- A crash in user code doesn't take down the webserver or daemon

Ingestion uses dlt to load source tables into PostgreSQL. Large tables use
incremental cursors; smaller reference tables are replaced on each load. The
`answers` table uses `(result_id, column_key)` as its key because the source
rebuilds answers with delete-and-insert, generating new row IDs. Explicit JSON
hints preserve structured fields rather than flattening them into child tables.
The users resource selects only `id`, `email`, and `status`; password digests
and OTP secrets stay in the source system.

dbt assets depend on the raw ingestion assets. An automation sensor materializes
downstream models after their inputs change. The [pipeline walkthrough](docs/pipelines/survey_platform-warehouse.md)
describes the run order and what happens when a load fails.

## Pipelines

| Pipeline | Client | Schedule | Docs |
|---|---|---|---|
| Survey platform — warehouse load and transformation | _example_ | configured in code | [docs](docs/pipelines/survey_platform-warehouse.md) |

Alerting is shared across pipelines. Run and asset-check sensors use the
`client` tag to select a Slack webhook. See [docs/pipelines/alerting.md](docs/pipelines/alerting.md).

## Adding a pipeline

1. Set up the client's Slack channel and webhook, following the ordered steps in
[docs/pipelines/alerting.md](docs/pipelines/alerting.md#adding-a-client). **Do this first**. A
`webhooks` entry pointing at a missing env var fails every run in the deployment.
2. Add assets under `src/survey_platform/defs/<area>/`, tagged `{CLIENT_TAG: "<client>"}`.
3. Define the job with `tags={CLIENT_TAG: "<client>"}` and its schedule.
4. Add asset checks, and tag the freshness sensor with `{CLIENT_TAG: "<client>"}`.
5. Add tests under `tests/`.
6. Write `docs/pipelines/<name>.md` and add a row to the table above.
