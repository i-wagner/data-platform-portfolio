from aws_cdk import (
    BundlingOptions,
    CustomResource,
    Duration,
    aws_ec2 as ec2,
    aws_lambda as lambda_,
    custom_resources as cr,
)
from constructs import Construct

from .rds import Rds


class DbInit(Construct):
    """Runs a one-time database initialisation job during CDK deployment.

    Creates any databases listed in `databases_to_create` on the given RDS
    instance if they do not already exist. Runs as a CloudFormation custom
    resource, so it executes automatically on `cdk deploy` once the RDS
    instance is ready. Re-runs only if `databases_to_create` changes.
    """

    def __init__(
        self,
        scope: Construct,
        construct_id: str,
        *,
        vpc: ec2.Vpc,
        rds_sg: ec2.SecurityGroup,
        database: Rds,
        databases_to_create: list[str],
    ) -> None:
        super().__init__(scope, construct_id)

        fn = lambda_.Function(
            self,
            "DbInitFn",
            runtime=lambda_.Runtime.PYTHON_3_12,
            handler="index.handler",
            timeout=Duration.seconds(30),
            vpc=vpc,
            vpc_subnets=ec2.SubnetSelection(
                subnet_type=ec2.SubnetType.PRIVATE_WITH_EGRESS,
            ),
            code=lambda_.Code.from_asset(
                "lambda/db_init",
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
            "Postgres from DbInit Lambda",
        )

        database.secret.grant_read(fn)

        CustomResource(
            self,
            "DbInitResource",
            service_token=cr.Provider(
                self, "Provider", on_event_handler=fn
            ).service_token,
            properties={
                "SecretArn": database.secret.secret_arn,
                "AdminDb": database.database_name,
                "Databases": databases_to_create,
            },
        )
