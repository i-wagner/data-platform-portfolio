import os

from sqlalchemy import create_engine, inspect
from sqlalchemy.engine import URL
from survey_platform.defs.ingest.survey_platform.loads import (
    pipeline,
    survey_platform_source,
)


def main() -> None:
    """Ingest the synthetic source and check the users column allowlist."""
    load_info = pipeline.run(survey_platform_source)
    load_info.raise_on_failed_jobs()

    warehouse = create_engine(
        URL.create(
            drivername="postgresql",
            username=os.environ["DESTINATION__POSTGRES__CREDENTIALS__USERNAME"],
            password=os.environ["DESTINATION__POSTGRES__CREDENTIALS__PASSWORD"],
            host=os.environ["DESTINATION__POSTGRES__CREDENTIALS__HOST"],
            port=int(os.environ["DESTINATION__POSTGRES__CREDENTIALS__PORT"]),
            database=os.environ["DESTINATION__POSTGRES__CREDENTIALS__DATABASE"],
        )
    )
    columns = {
        column["name"]
        for column in inspect(warehouse).get_columns("users", "raw_survey_platform")
    }
    expected = {"id", "email", "status"}
    excluded = {"password_digest", "otp_secret"}
    if not expected <= columns or columns & excluded:
        raise RuntimeError(
            "The demo users table did not match its column allowlist: "
            f"missing={sorted(expected - columns)}, "
            f"unexpected_sensitive={sorted(columns & excluded)}"
        )

    print("Loaded synthetic source tables into raw_survey_platform.")
    print("Verified password_digest and otp_secret were not copied.")


if __name__ == "__main__":
    main()
