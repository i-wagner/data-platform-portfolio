# Local pipeline demo

This demo runs the real dlt ingestion and dbt models against two local
PostgreSQL containers. The source tables contain synthetic rows only. No AWS
account, source application, Slack webhook, or production data is used.

## Run it

You need Docker and `uv`. From the repository root:

```bash
docker compose -f demo/compose.yaml up -d --wait

cd dbt
DBT_PROFILES_DIR=profiles uv run --env-file ../demo/demo.env dbt deps

cd ../dagster/survey_platform
uv run --env-file ../../demo/demo.env dg dev
```

Open `http://localhost:3000` and launch the `survey_platform_ingest` job. The
Dagster automation sensor then materializes the downstream dbt assets. The
warehouse uses a separate database from the source, as it would in deployment.

To check the ingestion and dbt steps without opening Dagster, run the same
commands as CI from a second terminal:

```bash
PYTHONPATH=dagster/survey_platform/src uv run --project dagster/survey_platform --env-file demo/demo.env \
  python demo/run_ingestion.py
DBT_PROFILES_DIR=profiles uv run --project dbt --env-file demo/demo.env \
  dbt build --target demo
DBT_PROFILES_DIR=profiles uv run --project dbt --env-file demo/demo.env \
  dbt run-operation build_surveys --target demo
```

The ingestion check confirms that `password_digest` and `otp_secret` from the
synthetic source users table are not copied to the warehouse. Dagster's local
development server uses temporary SQLite metadata; the source and warehouse
data persist in Docker volumes.

Reset the sample databases with:

```bash
docker compose -f demo/compose.yaml down -v
```
