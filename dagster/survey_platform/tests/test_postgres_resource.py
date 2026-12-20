import operator
from datetime import UTC, datetime

import pytest
from sqlalchemy import Column, DateTime, MetaData, String, Table, select
from sqlalchemy.dialects import postgresql

from survey_platform.defs.resources.postgres_resource import apply_filters

TBL = Table(
    "results",
    MetaData(),
    Column("survey_id", String),
    Column("status", String),
    Column("created_at", DateTime(timezone=True)),
    Column("external_respondent_id", String),
)


def _sql(filters) -> str:
    query = apply_filters(select(TBL.c.status), TBL, filters)

    return str(query.compile(dialect=postgresql.dialect()))


class TestApplyFilters:
    def test_plain_value_means_equality(self):
        assert "results.status = " in _sql({"status": "completed"})

    def test_operator_tuple_is_applied(self):
        sql = _sql({"created_at": (operator.gt, datetime(2026, 1, 1, tzinfo=UTC))})

        assert "results.created_at > " in sql

    def test_inequality_is_null_safe(self):
        sql = _sql(
            {"external_respondent_id": (lambda c, v: c.is_distinct_from(v), "test")}
        )

        assert "IS DISTINCT FROM" in sql

    def test_filters_are_combined_with_and(self):
        sql = _sql(
            {
                "status": (operator.eq, "completed"),
                "created_at": (operator.gt, datetime(2026, 1, 1, tzinfo=UTC)),
            }
        )

        assert "AND" in sql
        assert "results.status = " in sql
        assert "results.created_at > " in sql

    def test_no_filters_leaves_query_unchanged(self):
        assert "WHERE" not in _sql(None)
        assert "WHERE" not in _sql({})

    def test_unknown_column_raises(self):
        with pytest.raises(KeyError):
            _sql({"does_not_exist": "x"})
