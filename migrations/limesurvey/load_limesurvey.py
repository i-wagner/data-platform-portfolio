#!/usr/bin/env python
# /// script
# requires-python = ">=3.13"
# dependencies = [
#     "dlt[postgres,sql-database]>=1.30.0",
#     "pyarrow>=25.0.1",
#     "pymysql>=1.2.0",
#     "python-dotenv>=1.2.3",
#     "sqlalchemy>=2.0.52",
# ]
# ///
"""One-off copy of data from a legacy survey application into the data warehouse.

Both, source and destination require SSM port forwarding to be reached; see README.md for details.

Progress is checkpointed to loaded_tables.json after every table, so an
interrupted run resumes where it stopped. Delete that file to start over.
"""

import argparse
import json
import os
import pathlib
import re
import sys
import time
from dataclasses import dataclass
from typing import Literal, get_args

import dlt
import sqlalchemy as sa
from dlt.sources.sql_database import sql_table
from dotenv import load_dotenv

STATE_FILE = pathlib.Path(__file__).with_name("loaded_tables.json")

# Survey structure. Note that without `lime_questions` and `lime_answers` the
# response columns in the response tables (e.g. 123456X3X15) cannot be decoded.
CORE_TABLES = [
    "lime_surveys",  # survey registry: sid, owner, dates, active flag
    "lime_surveys_languagesettings",  # survey title / welcome text per language
    "lime_groups",  #  question groups, ordering
    "lime_questions",  #  qid, sid, title (the question code in response columns), type, question text
    "lime_answers",  #  answer option codes (labels)
    "lime_labels",  # shared label sets referenced by answer options
    "lime_labelsets",
]

ENV_FILE = pathlib.Path(__file__).with_name(".env")

Backend = Literal["pyarrow", "sqlalchemy"]


@dataclass
class Plan:
    core: list[str]
    responses: list[str]
    timings: list[str]
    missing_core: list[str]

    @property
    def all_tables(self) -> list[str]:
        return self.core + self.responses + self.timings


def is_junk(table: str) -> bool:
    """Backups and leftovers."""
    return (
        table.endswith(("_bck", "__XX", "_new"))
        or table.startswith("lime_old_tokens_")
        or bool(re.fullmatch(r"lime_tokens_\d+", table))
    )


def is_response_table(table: str) -> bool:
    """The actual survey responses of participants. One response table per survey, e.g., `lime_survey_123456`."""
    return bool(re.fullmatch(r"lime_survey_\d+", table))


def is_timings_table(table: str) -> bool:
    """Per-page durations for a survey, e.g. `lime_survey_123456_timings`."""
    return bool(re.fullmatch(r"lime_survey_\d+_timings", table))


def build_plan(engine: sa.Engine, include_timings: bool, source_schema: str) -> Plan:
    """Build copy plan: which table to copy, which to ignore."""
    existing = sa.inspect(engine).get_table_names(schema=source_schema)
    filtered = [name for name in existing if not is_junk(name)]

    return Plan(
        core=[t for t in CORE_TABLES if t in existing],
        responses=sorted(t for t in filtered if is_response_table(t)),
        timings=(
            sorted(t for t in filtered if is_timings_table(t))
            if include_timings
            else []
        ),
        missing_core=[t for t in CORE_TABLES if t not in existing],
    )


def report_plan(plan: Plan, size_gb: float) -> None:
    """Print what the run intends to copy."""
    if plan.missing_core:
        print(
            f"\nWARNING: expected core tables not found: {', '.join(plan.missing_core)}"
        )
    print(f"core: {len(plan.core)}")
    print(f"responses: {len(plan.responses)}")
    print(f"timings: {len(plan.timings)}")
    print(f"total: {len(plan.all_tables)} tables, ~{size_gb:.1f} GB on disk")


def total_size_gb(engine: sa.Engine, source_schema: str, tables: list[str]) -> float:
    """Approximate on-disk size of to-be-copied tables."""
    if not tables:
        return 0.0

    query = sa.text("""
        SELECT COALESCE(SUM(data_length + index_length), 0) / 1073741824
        FROM information_schema.tables
        WHERE table_schema = :schema AND table_name IN :tables
        """).bindparams(sa.bindparam("tables", expanding=True))
    with engine.connect() as con:
        total_gb = con.execute(
            query, {"schema": source_schema, "tables": tables}
        ).scalar()

    return float(total_gb) if total_gb is not None else 0.0


def oversized_tables(
    engine: sa.Engine, source_schema: str, tables: list[str], limit: int = 1600
) -> dict[str, int]:
    """Selected tables that Postgres cannot hold, since they exceed the internal column limit of 1_600.

    LimeSurvey can exceed this limit on surveys with large matrix questions, which produce
    one column per row/subquestion combination.
    """
    if not tables:
        return {}

    query = sa.text("""
      SELECT table_name, COUNT(*)
      FROM information_schema.columns
      WHERE table_schema = :schema AND table_name IN :tables
      GROUP BY table_name
      HAVING COUNT(*) > :limit
      ORDER BY COUNT(*) DESC
      """).bindparams(sa.bindparam("tables", expanding=True))
    with engine.connect() as con:
        rows = con.execute(
            query, {"schema": source_schema, "tables": tables, "limit": limit}
        )
        return {row[0]: row[1] for row in rows}


def report_oversized(oversized: dict[str, int], skip_oversized: bool) -> bool:
    """Print any tables too wide for Postgres. Return False if the run should stop."""
    if not oversized:
        return True

    print(f"\n{len(oversized)} table(s) exceed the Postgres column limit:")
    for table, cols in list(oversized.items())[:10]:
        print(f"{table}: {cols} columns")

    if not skip_oversized:
        print(
            "\nThese will fail. Re-run with --skip-oversized to copy everything else,\n"
            "then handle them separately (unpivot, or split by question group)."
        )
        return False

    print("\n--skip-oversized set: these will be excluded.\n")
    return True


def load_state(state_file: pathlib.Path) -> set[str]:
    if state_file.exists():
        return set(json.loads(state_file.read_text()))

    return set()


def save_state(state_file: pathlib.Path, done: set[str]) -> None:
    state_file.write_text(json.dumps(sorted(done), indent=0))


def copy_table(
    pipeline: dlt.Pipeline,
    table: str,
    source_url: str,
    source_schema: str,
    backend: Backend,
    chunk_size: int = 50_000,
) -> None:
    """Copy one table from source to destination via full-refresh."""
    source = sql_table(
        credentials=source_url,
        schema=source_schema,
        table=table,
        backend=backend,
        reflection_level="full_with_precision",
        chunk_size=chunk_size,
    )
    pipeline.run(source, write_disposition="replace")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--dry-run", action="store_true", help="preflight only, copy nothing"
    )
    parser.add_argument(
        "--timings", action="store_true", help="also copy lime_survey_*_timings"
    )
    parser.add_argument(
        "--skip-oversized",
        action="store_true",
        help="skips tables with more columns than Postgres allows",
    )
    parser.add_argument(
        "--backend",
        default="pyarrow",
        choices=get_args(Backend),
        help="pyarrow is faster; sqlalchemy tolerates MySQL zero-dates (0000-00-00 00:00:00)",
    )
    parser.add_argument(
        "--only", nargs="*", help="copy just these tables (for retries)"
    )

    return parser.parse_args()


def main() -> int:
    args = parse_args()
    load_dotenv(ENV_FILE)
    mysql_url = os.environ["LEGACY_MYSQL_URL"]
    source_schema = os.environ["LEGACY_MYSQL_SCHEMA"]
    target_dataset = os.environ["WAREHOUSE_TARGET_SCHEMA"]

    engine = sa.create_engine(mysql_url, pool_pre_ping=True)
    plan = build_plan(engine, args.timings, source_schema)
    if not args.only:
        report_plan(plan, total_size_gb(engine, source_schema, plan.all_tables))
    oversized = oversized_tables(engine, source_schema, plan.all_tables)
    if not report_oversized(oversized, args.skip_oversized):
        return 1

    if args.dry_run:
        return 0

    done = load_state(STATE_FILE)
    if args.only:
        remaining = list(args.only)
    else:
        selected = [t for t in plan.all_tables if t not in oversized]
        remaining = [t for t in selected if t not in done]
    print(f"\n{len(done)} tables already loaded, {len(remaining)} tables to go\n")

    failed: dict[str, str] = {}
    run_started = time.monotonic()
    pipeline = dlt.pipeline(
        pipeline_name="survey_platform_legacy",
        destination="postgres",
        dataset_name=target_dataset,
    )
    for i, table in enumerate(remaining, start=1):
        prefix = f"[{i}/{len(remaining)}] {table}"
        started = time.monotonic()

        try:
            copy_table(pipeline, table, mysql_url, source_schema, args.backend)
        except Exception as exc:
            # Skip a failed table, and rerun it later instead of aborting the entire run
            failed[table] = f"{type(exc).__name__}: {exc}"
            print(f"{prefix} FAILED — {failed[table]}")
            continue
        done.add(table)
        save_state(STATE_FILE, done)

        elapsed = time.monotonic() - started
        rate = (time.monotonic() - run_started) / i
        eta_min = rate * (len(remaining) - i) / 60
        print(f"{prefix} ok ({elapsed:.1f}s, eta {eta_min:.0f}m)")

    total_min = (time.monotonic() - run_started) / 60
    copied = len(remaining) - len(failed)
    print(
        f"\ncopied {copied}/{len(remaining)} tables into "
        f"{target_dataset} in {total_min:.0f}m"
    )
    if failed:
        print(f"\n{len(failed)} failed:")
        for table, err in failed.items():
            print(f"{table}: {err}")
        print(f"\nRetry with: --only {' '.join(failed)}")
    if oversized:
        print(
            f"\n{len(oversized)} skipped as too wide for Postgres: {', '.join(oversized)}"
        )

    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
