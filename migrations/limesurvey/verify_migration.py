#!/usr/bin/env python
# /// script
# requires-python = ">=3.13"
# dependencies = [
#     "psycopg2-binary>=2.9.10",
#     "pymysql>=1.2.0",
#     "python-dotenv>=1.0.0",
#     "sqlalchemy>=2.0.52",
# ]
# ///
"""Verify the legacy survey application migration against the source database.

Compares source (MySQL) and destination (warehouse Postgres) for every table
listed in loaded_tables.json:
- exact row count on both sides
- column count on both sides (catches columns dlt failed to type)

Requires an authorized tunnel to the legacy MySQL source. Reads the same .env as
load_limesurvey.py.
"""

import argparse
import json
import os
import pathlib
import sys
from dataclasses import dataclass, field

import sqlalchemy as sa
from dotenv import load_dotenv

ENV_FILE = pathlib.Path(__file__).with_name(".env")
STATE_FILE = pathlib.Path(__file__).with_name("loaded_tables.json")


@dataclass
class Report:
    checked: int = 0
    empty_and_absent: list[str] = field(default_factory=list)
    missing: list[tuple[str, int]] = field(default_factory=list)
    row_mismatch: list[tuple[str, int, int]] = field(default_factory=list)
    column_mismatch: list[tuple[str, int, int]] = field(default_factory=list)
    extra: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not (self.missing or self.row_mismatch or self.column_mismatch)


def loaded_tables(state_file: pathlib.Path) -> list[str]:
    """Tables the loader recorded as copied."""
    return sorted(json.loads(state_file.read_text()))


def table_shape(con: sa.Connection, schema: str, table: str) -> tuple[int, int]:
    """Exact row count and column count for one table."""
    preparer = con.dialect.identifier_preparer
    qualified = f"{preparer.quote(schema)}.{preparer.quote(table)}"

    rows = con.execute(sa.text(f"SELECT COUNT(*) FROM {qualified}")).scalar_one()
    cols = con.execute(
        sa.text(
            "SELECT COUNT(*) FROM information_schema.columns "
            "WHERE table_schema = :schema AND table_name = :table "
            "AND column_name NOT LIKE '\\_dlt%'"
        ),
        {"schema": schema, "table": table},
    ).scalar_one()

    return rows, cols


def target_tables(con: sa.Connection, schema: str) -> set[str]:
    """Table names present in the target schema."""
    rows = con.execute(
        sa.text(
            "SELECT table_name FROM information_schema.tables "
            "WHERE table_schema = :schema AND table_name NOT LIKE '\\_dlt%'"
        ),
        {"schema": schema},
    )
    return {r[0] for r in rows}


def compare(
    source: sa.Engine,
    target: sa.Engine,
    tables: list[str],
    verbose: bool,
    source_schema: str,
    target_schema: str,
) -> Report:
    report = Report()

    with source.connect() as src, target.connect() as dst:
        present = target_tables(dst, target_schema)

        for i, table in enumerate(tables, start=1):
            src_rows, src_cols = table_shape(src, source_schema, table)
            report.checked += 1

            if table.lower() not in present:
                # dlt creates no table for a resource that yields no rows.
                (report.empty_and_absent if src_rows == 0 else report.missing).append(
                    table if src_rows == 0 else (table, src_rows)
                )
                continue

            dst_rows, dst_cols = table_shape(dst, target_schema, table.lower())
            if dst_rows != src_rows:
                report.row_mismatch.append((table, src_rows, dst_rows))
            if dst_cols != src_cols:
                report.column_mismatch.append((table, src_cols, dst_cols))

            if verbose:
                print(f"[{i}/{len(tables)}] {table}: {src_rows} rows, {src_cols} cols")

        report.extra = sorted(present - {t.lower() for t in tables})

    return report


def print_report(report: Report) -> None:
    print(f"\ntables checked: {report.checked}")
    print(f"empty in source, absent: {len(report.empty_and_absent)} (expected)")

    if report.empty_and_absent:
        print(f"{', '.join(report.empty_and_absent)}")

    if report.missing:
        print(
            f"\nMISSING ({len(report.missing)}) — rows in source, no table in warehouse:"
        )
        for table, n in report.missing:
            print(f"  {table}: {n} rows")

    if report.row_mismatch:
        print(f"\nROW MISMATCH ({len(report.row_mismatch)}):")
        for table, src, dst in report.row_mismatch:
            print(f"{table}: source={src} target={dst} diff={dst - src}")

    if report.column_mismatch:
        print(f"\nCOLUMN MISMATCH ({len(report.column_mismatch)}):")
        for table, src, dst in report.column_mismatch:
            print(f"{table}: source={src} target={dst} diff={dst - src}")

    if report.extra:
        print(f"\nIN WAREHOUSE BUT NOT LOADED BY THIS SCRIPT ({len(report.extra)}):")
        print(f"{', '.join(report.extra)}")

    print("\nOK — source and warehouse agree" if report.ok else "\nFAILED — see above")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--verbose", action="store_true", help="print every table as it is checked"
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    load_dotenv(ENV_FILE)
    source_schema = os.environ["LEGACY_MYSQL_SCHEMA"]
    target_schema = os.environ["WAREHOUSE_TARGET_SCHEMA"]

    tables = loaded_tables(STATE_FILE)
    print(f"verifying {len(tables)} tables from {STATE_FILE.name}\n")

    source = sa.create_engine(os.environ["LEGACY_MYSQL_URL"], pool_pre_ping=True)
    target = sa.create_engine(
        os.environ["DESTINATION__POSTGRES__CREDENTIALS"], pool_pre_ping=True
    )

    report = compare(
        source, target, tables, args.verbose, source_schema, target_schema
    )
    print_report(report)

    return 0 if report.ok else 1


if __name__ == "__main__":
    sys.exit(main())
