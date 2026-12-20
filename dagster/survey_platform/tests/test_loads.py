import pytest
from sqlalchemy import Column, MetaData, String, Table, select

from survey_platform.defs.ingest.survey_platform.loads import (
    INCREMENTAL_TABLES,
    REPLACE_TABLES,
    _adapt_query,
    survey_platform,
)


@pytest.fixture(scope="module")
def resources():
    return survey_platform().resources


class TestSurveyPlatformSource:
    def test_every_configured_table_has_a_resource(self, resources):
        assert set(resources) == set(INCREMENTAL_TABLES) | set(REPLACE_TABLES)

    def test_no_table_is_registered_twice(self):
        assert not set(INCREMENTAL_TABLES) & set(REPLACE_TABLES)


class TestWriteDispositions:
    def test_incremental_tables_upsert(self, resources):
        for table in INCREMENTAL_TABLES:
            assert resources[table].write_disposition == {
                "disposition": "merge",
                "strategy": "upsert",
            }

    def test_replace_tables_are_full_refresh(self, resources):
        for table in REPLACE_TABLES:
            assert resources[table].write_disposition == "replace"

    def test_incremental_tables_have_a_primary_key(self, resources):
        for table, config in INCREMENTAL_TABLES.items():
            columns = resources[table].compute_table_schema()["columns"]
            keys = {name for name, col in columns.items() if col.get("primary_key")}
            primary_key = config["primary_key"]
            expected = (
                {primary_key} if isinstance(primary_key, str) else set(primary_key)
            )
            assert keys == expected


class TestColumnHints:
    """Without an explicit hint, reflection lands JSON/array columns as text."""

    @pytest.mark.parametrize(
        "table,config", [*INCREMENTAL_TABLES.items(), *REPLACE_TABLES.items()]
    )
    def test_json_columns_are_hinted(self, resources, table, config):
        hinted = {
            name
            for name, col in resources[table].columns.items()
            if col.get("data_type") == "json"
        }

        assert hinted == set(config.get("json_columns", []))


def test_users_query_excludes_sensitive_columns():
    table = Table(
        "users",
        MetaData(),
        Column("id", String),
        Column("email", String),
        Column("status", String),
        Column("password_digest", String),
        Column("otp_secret", String),
    )
    query = _adapt_query(REPLACE_TABLES["users"]["include_columns"], [])(
        select(table), table
    )

    selected_columns = {column.name for column in query.selected_columns}
    assert selected_columns == {"id", "email", "status"}
