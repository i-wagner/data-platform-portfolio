import json

import boto3
import psycopg2


def handler(event, context) -> dict:
    """Create missing databases on the RDS instance.

    Runs as a CloudFormation custom resource. On Delete events, does nothing
    - databases are never dropped automatically.

    Args:
        event: CloudFormation custom resource event. Expects ResourceProperties
            with SecretArn, AdminDb, and Databases.
        context: Lambda context object (unused).
    """
    if event["RequestType"] == "Delete":
        return {"Status": "SUCCESS"}

    props = event["ResourceProperties"]

    secret = json.loads(
        boto3.client("secretsmanager").get_secret_value(SecretId=props["SecretArn"])[
            "SecretString"
        ]
    )

    conn = psycopg2.connect(
        host=secret["host"],
        port=secret["port"],
        user=secret["username"],
        password=secret["password"],
        dbname=props["AdminDb"],
    )
    conn.autocommit = True
    with conn.cursor() as cur:
        for db in props["Databases"]:
            cur.execute("SELECT 1 FROM pg_database WHERE datname = %s", (db,))
            if not cur.fetchone():
                cur.execute(f'CREATE DATABASE "{db}"')
                print(f"Created database: {db}", flush=True)
            else:
                print(f"Database already exists, skipping: {db}", flush=True)
    conn.close()

    return {"Status": "SUCCESS"}
