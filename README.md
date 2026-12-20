# Data engineering platform

Generalized portfolio version of an end-to-end data platform I built. Python and dlt ingest survey application data into PostgreSQL; Dagster orchestrates ingestion and dbt transformations; AWS CDK defines the supporting infrastructure.

## Architecture

```mermaid
flowchart LR
    source[Survey application] --> ingest[dlt ingestion] --> warehouse[PostgreSQL]
    warehouse --> transform[dbt models]
    dagster[Dagster] -. orchestrates .-> ingest
    dagster -. orchestrates .-> transform
```

The design separates source ingestion from transformation, incrementally loads large changing tables, replaces smaller reference tables, and documents failure behavior in the Dagster asset graph.

## Engineering examples

- [Dagster pipeline walkthrough](dagster/survey_platform/docs/pipelines/survey_platform-warehouse.md) — asset dependencies, automation, and partial-load failure behavior.
- [Survey dimension model](dbt/models/analytics/survey_platform/dim_surveys.sql) — joins base survey data with derived metrics while preserving surveys with no questions.

## Run the demo

The [local demo](demo/README.md) uses synthetic data and local PostgreSQL
containers to exercise ingestion and dbt without AWS credentials or access to
the source application.

The repository also includes CDK infrastructure, alerting and export resources, and a generalized legacy migration example. See the [Dagster](dagster/README.md), [dbt](dbt/README.md), and [CDK](infra/cdk/README.md) READMEs for component details.

Source-specific names, data, and deployment settings have been generalized. The repository contains no production data or deployment credentials. AWS deployment examples use placeholders and require configuration for an account you control.
