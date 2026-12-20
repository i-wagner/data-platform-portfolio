import json

import boto3
import psycopg2

SERVICE_USERNAME = "dagster"


def _get_secret(secret_arn: str) -> dict:
    """Return the secret value for a given ARN."""
    return json.loads(
        boto3.client("secretsmanager").get_secret_value(SecretId=secret_arn)[
            "SecretString"
        ]
    )


def handler(event, context) -> dict:
    """Create the Dagster service account if it does not already exist.

    Runs as a CloudFormation custom resource. On Delete events, does nothing
    - users are never dropped automatically.

    Args:
        event: CloudFormation custom resource event. Expects ResourceProperties
            with AdminSecretArn, DagsterSecretArn, AdminDb, and
            DatabasesToGrant.
        context: Lambda context object (unused).
    """
    if event["RequestType"] == "Delete":
        return {"Status": "SUCCESS"}

    props = event["ResourceProperties"]

    admin = _get_secret(props["AdminSecretArn"])
    dagster = _get_secret(props["DagsterSecretArn"])

    # Create/update service user
    with psycopg2.connect(
        host=admin["host"],
        port=admin["port"],
        user=admin["username"],
        password=admin["password"],
        dbname=props["AdminDb"],
    ) as conn:
        conn.autocommit = True
        with conn.cursor() as cur:
            cur.execute(
                "SELECT 1 FROM pg_roles WHERE rolname = %s",
                (SERVICE_USERNAME,),
            )
            if not cur.fetchone():
                cur.execute(
                    f"CREATE USER {SERVICE_USERNAME} WITH PASSWORD %s",
                    (dagster["password"],),
                )
            else:
                # Always alter password in case of password rotation
                cur.execute(
                    f"ALTER USER {SERVICE_USERNAME} WITH PASSWORD %s",
                    (dagster["password"],),
                )

            # Grant connect and schema ownership
            for db in props["DatabasesToGrant"]:
                cur.execute(f'GRANT CONNECT ON DATABASE "{db}" TO {SERVICE_USERNAME}')
                cur.execute(f'GRANT CREATE ON DATABASE "{db}" TO {SERVICE_USERNAME}')

    # Grant full access on dagster_metadata so Dagster can manage its own
    # internal tables
    with psycopg2.connect(
        host=admin["host"],
        port=admin["port"],
        user=admin["username"],
        password=admin["password"],
        dbname="dagster_metadata",
    ) as conn:
        conn.autocommit = True
        with conn.cursor() as cur:
            cur.execute(f"GRANT ALL ON SCHEMA public TO {SERVICE_USERNAME}")
            cur.execute(f"GRANT CREATE ON SCHEMA public TO {SERVICE_USERNAME}")
            cur.execute(
                f"GRANT ALL ON ALL TABLES IN SCHEMA public TO {SERVICE_USERNAME}"
            )
            cur.execute(
                f"GRANT ALL ON ALL SEQUENCES IN SCHEMA public TO {SERVICE_USERNAME}"
            )
            cur.execute(
                f"ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT ALL ON TABLES TO {SERVICE_USERNAME}"
            )
            cur.execute(
                f"ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT ALL ON SEQUENCES TO {SERVICE_USERNAME}"
            )

    return {"Status": "SUCCESS"}
