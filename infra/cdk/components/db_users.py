from aws_cdk import (
    BundlingOptions,
    CustomResource,
    Duration,
    aws_ec2 as ec2,
    aws_lambda as lambda_,
    aws_secretsmanager as secretsmanager,
    custom_resources as cr,
)
from constructs import Construct

from .rds import Rds


class DbUsers(Construct):
    """Creates Postgres service accounts during CDK deployment.

    Creates a Dagster service account with access to the Dagster metadata and
    analytical databases, but without superuser or admin privileges. Runs as a
    CloudFormation custom resource, so it executes automatically on
    `cdk deploy` once the RDS instance and databases are ready. Re-runs only
    if the configuration changes.

    The Dagster service account password is auto-generated and stored in
    Secrets Manager at `secret_name`. Use `dagster_secret` to grant other
    constructs read access to it.

    Args:
        scope: Parent construct.
        construct_id: Logical ID within the CDK tree.
        vpc: The VPC the RDS instance lives in.
        rds_sg: The RDS security group. An ingress rule allowing the Lambda
            to reach Postgres is added automatically.
        database: The Rds construct. Its admin secret is used to create the
            service account.
        secret_name: Path in Secrets Manager where the Dagster service account
            password will be stored (e.g. "survey_platform/staging/dagster").
        databases_to_grant: Names of databases the Dagster user should have
            full access to.
    """

    def __init__(
        self,
        scope: Construct,
        construct_id: str,
        *,
        vpc: ec2.Vpc,
        rds_sg: ec2.SecurityGroup,
        database: Rds,
        secret_name: str,
        databases_to_grant: list[str],
    ) -> None:
        super().__init__(scope, construct_id)

        # Auto-generate and store credentials for the Dagster service account.
        self.dagster_secret = secretsmanager.Secret(
            self,
            "DagsterSecret",
            secret_name=secret_name,
            description="Dagster service account credentials for the analytics database",
            generate_secret_string=secretsmanager.SecretStringGenerator(
                secret_string_template='{"username": "dagster"}',
                generate_string_key="password",
                exclude_characters=" %+~`#$&*()|[]{}:;<>?!'/@\"\\",
                password_length=30,
            ),
        )

        fn = lambda_.Function(
            self,
            "DbUsersFn",
            runtime=lambda_.Runtime.PYTHON_3_12,
            handler="index.handler",
            timeout=Duration.seconds(30),
            vpc=vpc,
            vpc_subnets=ec2.SubnetSelection(
                subnet_type=ec2.SubnetType.PRIVATE_WITH_EGRESS,
            ),
            code=lambda_.Code.from_asset(
                "lambda/db_users",
                bundling=BundlingOptions(
                    image=lambda_.Runtime.PYTHON_3_12.bundling_image,
                    platform="linux/amd64",
                    command=[
                        "bash",
                        "-c",
                        "pip install -r requirements.txt -t /asset-output && cp index.py /asset-output",
                    ],
                ),
            ),
        )

        rds_sg.add_ingress_rule(
            fn.connections.security_groups[0],
            ec2.Port.tcp(5432),
            "Postgres from DbUsers Lambda",
        )

        database.secret.grant_read(fn)
        self.dagster_secret.grant_read(fn)

        CustomResource(
            self,
            "DbUsersResource",
            service_token=cr.Provider(
                self,
                "Provider",
                on_event_handler=fn,
            ).service_token,
            properties={
                "AdminSecretArn": database.secret.secret_arn,
                "DagsterSecretArn": self.dagster_secret.secret_arn,
                "AdminDb": database.database_name,
                "DatabasesToGrant": databases_to_grant,
            },
        )
