import operator
from collections.abc import Callable, Mapping, Sequence
from typing import Any

import dagster as dg
from pydantic import PrivateAttr
from sqlalchemy import (
    URL,
    ColumnElement,
    Engine,
    MetaData,
    Row,
    Table,
    create_engine,
    select,
)

FilterOp = Callable[[Any, Any], ColumnElement[bool]]
Filters = Mapping[str, object | tuple[FilterOp, object]]


def apply_filters(query, tbl, filters: Filters | None):
    """Append each filter to the WHERE clause. Plain values mean equality."""
    for column, condition in (filters or {}).items():
        op, value = (
            condition
            if isinstance(condition, tuple) and callable(condition[0])
            else (operator.eq, condition)
        )
        query = query.where(op(tbl.c[column], value))
    return query


class PostgresResource(dg.ConfigurableResource):
    """Dagster resource for connecting to and querying a PostgreSQL database."""

    host: str
    port: int
    user: str
    password: str
    database: str

    _engine: Engine = PrivateAttr()
    _metadata: MetaData = PrivateAttr()

    def setup_for_execution(self, context: dg.InitResourceContext) -> None:
        """Prepare resource for execution.

        Dagster lifecycle hook.
        """
        self._engine = create_engine(
            URL.create(
                "postgresql",
                username=self.user,
                password=self.password,
                host=self.host,
                port=self.port,
                database=self.database,
            ),
            pool_pre_ping=True,
            connect_args={
                "connect_timeout": 10,
                "keepalives": 1,
                "keepalives_idle": 30,
                "keepalives_interval": 10,
                "keepalives_count": 3,
                "options": "-c statement_timeout=60000",
            },
        )
        self._metadata = MetaData()

    def teardown_after_execution(self, context: dg.InitResourceContext) -> None:
        """Post-execution steps to be performed after resource is done being used.

        Dagster lifecycle hook.
        """
        self._engine.dispose()

    def fetch_data(
        self,
        survey_id: str,
        schema: str,
        table: str,
        col: list[str] | None = None,
        filters: Filters | None = None,
    ) -> Sequence[Row]:
        """Fetch all data (or selected columns) from a table."""
        key = f"{schema}.{table}"
        if key in self._metadata.tables:
            tbl = self._metadata.tables[key]
        else:
            tbl = Table(
                table, self._metadata, schema=schema, autoload_with=self._engine
            )

        columns = (
            [tbl.c[c] for c in col] if col else [tbl]
        )  # `SELECT *` if no input `col` passed
        query = apply_filters(
            select(*columns).where(tbl.c.survey_id == survey_id), tbl, filters
        )

        with self._engine.connect() as conn:
            return conn.execute(query).fetchall()
