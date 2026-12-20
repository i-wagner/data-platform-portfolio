from collections.abc import Iterable
from datetime import UTC, datetime

import dlt
from dlt.common.schema.typing import TColumnSchema
from dlt.extract import DltResource
from dlt.sources.credentials import ConnectionStringCredentials
from dlt.sources.sql_database import sql_table
from sqlalchemy import Text, cast as sa_cast, func as sa_func

SCHEMA = "public"
BACKEND = "pyarrow"
CHUNK_SIZE = 50_000
REFLECTION_LEVEL = "full"

# Large tables that are costly to run a full-refresh on
INCREMENTAL_TABLES = {
    "results": {
        "cursor": "updated_at",
        "primary_key": ("id",),
        "json_columns": [
            "data",
            "metadata",
            "metrics",
        ],  # Specifying them explicitly prevents DLT from normalizing them
    },
    "answers": {
        # The source does NOT upsert, despite having an `updated_at` column.
        # Instead it is populated via delete + insert: each flatten, first,
        # deletes all existing rows with the corresponding `result_id` from the
        # table (if any exist), and then inserts the newly flattened versions.
        # This creates a fresh `created_at` and `updated_at` whenever results
        # are flattened.
        "cursor": "updated_at",
        # Every time this table is updated at the source a new primary key is
        # generated (see comment above), we can't use `id` to uniquely
        # identify rows during incremental loading. Instead, rely on the natural
        # key, which is a combination of `result_id` and `column_key`.
        "primary_key": ("result_id", "column_key"),
        "json_columns": [
            "value_locales",
        ],
        "lag": 300,
    },
}

# Smaller tables that can be fully refresh easily
REPLACE_TABLES = {
    "folders": {},
    # The source also has password digests and OTP secrets. Neither is needed
    # downstream, so do not extract them into the warehouse.
    "users": {"include_columns": ["id", "email", "status"]},
    "surveys": {
        "json_columns": [
            "countries",
            "clients",
            "data",
            "metrics",
        ],  # Array/JSON colums
    },
    "permissions": {},
    "roles": {},
    "user_roles": {},
}


def _column_hints(config: dict) -> dict[str, TColumnSchema]:
    """Apply column hints.

    Used to declare JSON columns, which prevents dlt to flatten them into
    separate tables.
    """
    hints: dict[str, TColumnSchema] = {}
    for col in config.get("json_columns", []):
        hints[col] = {"data_type": "json"}

    # primary_key=` in the `sql_table` resource is dropped when
    # `defer_table_reflect` is true: the columns do not exist in the schema yet
    # for it to attach to. Declaring them here creates the entries.
    for col in config.get("primary_key", ()):
        hints[col] = {**hints.get(col, {}), "primary_key": True}

    return hints


def _adapt_query(include_columns: list[str] | None, json_columns: list[str]):
    """Filter selected columns and serialize JSON/array values server-side.

    Arrow has no JSON type, so dlt otherwise falls back to per-row Python
    serialization, which slows extraction down considerably. `to_json` is used
    rather than a plain cast because `surveys.clients` and `countries` are Postgres
    arrays: a plain cast yields the array literal `{YEF}`, which the `json`
    column hint then fails to parse on COPY.
    """
    if not json_columns and not include_columns:
        return None

    def adapt(query, table):
        columns = include_columns or list(table.c.keys())
        return query.with_only_columns(
            *(
                (
                    sa_cast(sa_func.to_json(table.c[col]), Text).label(col)
                    if col in json_columns
                    else table.c[col]
                )
                for col in columns
            )
        )

    return adapt


@dlt.source(name="survey_platform")
def survey_platform(
    credentials: ConnectionStringCredentials = dlt.secrets.value,
) -> Iterable[DltResource]:
    """Specifies the data source to load."""
    # Incremental tables
    for table, config in INCREMENTAL_TABLES.items():
        resource = sql_table(
            credentials=credentials,
            schema=SCHEMA,
            table=table,
            included_columns=config.get("include_columns"),
            backend=BACKEND,
            chunk_size=CHUNK_SIZE,
            reflection_level=REFLECTION_LEVEL,
            incremental=dlt.sources.incremental(
                config["cursor"],
                initial_value=datetime(1970, 1, 1, tzinfo=UTC),
                # `results.updated_at` is unindexed, so an ORDER BY would add a
                # sort on top of the table scan. dlt tracks the max cursor value
                # it observes regardless, so incremental state stays correct.
                row_order=None,
                lag=config.get("lag"),
            ),
            query_adapter_callback=_adapt_query(
                config.get("include_columns"), config.get("json_columns", [])
            ),
            defer_table_reflect=True,
        )
        resource.apply_hints(
            primary_key=config["primary_key"],
            write_disposition={"disposition": "merge", "strategy": "upsert"},
            columns=_column_hints(config) or None,
        )

        yield resource

    # Full refresh tables
    for table, config in REPLACE_TABLES.items():
        resource = sql_table(
            credentials=credentials,
            schema=SCHEMA,
            table=table,
            included_columns=config.get("include_columns"),
            backend=BACKEND,
            chunk_size=CHUNK_SIZE,
            reflection_level=REFLECTION_LEVEL,
            query_adapter_callback=_adapt_query(
                config.get("include_columns"), config.get("json_columns", [])
            ),
            defer_table_reflect=True,
        )
        resource.apply_hints(
            write_disposition="replace",
            columns=_column_hints(config) or None,
        )

        yield resource


# The Arrow normalizer omits this metadata column by default. dbt uses it as
# the incremental watermark for answers, so keep it on every extracted row.
dlt.config["normalize.parquet_normalizer.add_dlt_load_id"] = True

survey_platform_source = survey_platform()

pipeline = dlt.pipeline(
    pipeline_name="ingest_survey_platform_raw_incremental",
    destination="postgres",
    dataset_name="raw_survey_platform",  # Target schema
    progress="log",
)
