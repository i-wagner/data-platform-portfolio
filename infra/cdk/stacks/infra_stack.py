from aws_cdk import Duration, RemovalPolicy, Stack, Tags, aws_s3 as s3
from components.db_init import DbInit
from components.db_users import DbUsers
from components.ec2 import Ec2
from components.ecr import Ecr
from components.network import Network
from components.rds import Rds
from constructs import Construct


class InfraStack(Stack):
    """Provision the data infrastructure for the survey platform.

    Includes a VPC, an EC2 instance running Dagster, and a single RDS instance
    that hosts both, the Dagster metadata database and the actual analytical
    database. External access to the RDS instance and Dagster UI is restricted
    to configured trusted network ranges.
    """

    def __init__(
        self,
        scope: Construct,
        construct_id: str,
        secret_name: str,
        dagster_secret_name: str,
        vpc_id: str,
        docker_version: str,
        docker_compose_version: str,
        ami_id: str,
        vpn_egress_ips: list[str] | None,
        extra_secrets: list[str] | None,
        ses_identities: list[str] | None,
        ec2_instance_type: str,
        rds_allocated_storage: int,
        jumpbox_sg_id: str | None = None,
        **kwargs,
    ) -> None:
        super().__init__(scope, construct_id, **kwargs)
        Tags.of(self).add("project", "survey_platform-data-infra")
        Tags.of(self).add("env", "prod")

        network = Network(
            self,
            "Network",
            vpc_id=vpc_id,
            vpn_egress_ips=vpn_egress_ips,
        )

        database = Rds(
            self,
            "Postgres",
            vpc=network.vpc,
            security_groups=[network.rds_sg],
            database_name="dagster_metadata",
            secret_name=secret_name,
            secret_username="survey_platform_admin",
            removal_policy=RemovalPolicy.RETAIN,
            allocated_storage=rds_allocated_storage,
        )
        Tags.of(database).add("Name", "survey_platform-analytics-db")
        Tags.of(database).add("component", "rds")

        db_init = DbInit(
            self,
            "DbInit",
            vpc=network.vpc,
            rds_sg=network.rds_sg,
            database=database,
            databases_to_create=["survey_platform"],
        )

        db_users = DbUsers(
            self,
            "DbUsers",
            vpc=network.vpc,
            rds_sg=network.rds_sg,
            database=database,
            secret_name=dagster_secret_name,
            databases_to_grant=["survey_platform"],
        )
        db_users.node.add_dependency(db_init)

        compute_logs_bucket = s3.Bucket(
            self,
            "DagsterComputeLogs",
            bucket_name=f"dagster-compute-logs-{self.account}",
            lifecycle_rules=[s3.LifecycleRule(expiration=Duration.days(90))],
            removal_policy=RemovalPolicy.DESTROY,
            auto_delete_objects=True,
        )
        Tags.of(compute_logs_bucket).add("component", "s3")

        data_export_bucket = s3.Bucket(
            self,
            "ClientDataExport",
            bucket_name=f"client-data-export-{self.account}",
            enforce_ssl=True,
            removal_policy=RemovalPolicy.RETAIN,
            block_public_access=s3.BlockPublicAccess.BLOCK_ALL,
            lifecycle_rules=[
                s3.LifecycleRule(
                    prefix="exports/",
                    expiration=Duration.days(365),
                )
            ],
        )
        Tags.of(data_export_bucket).add("component", "s3")

        ecr_repos = Ecr(self, "Ecr")

        ec2_instance = Ec2(
            self,
            "Ec2Instance",
            vpc=network.vpc,
            security_group=network.dagster_sg,
            jumpbox_sg_id=jumpbox_sg_id,
            database=database,
            compute_logs_bucket=compute_logs_bucket,
            data_export_bucket=data_export_bucket,
            ecr_repos=[ecr_repos.dagster_repo, ecr_repos.user_code_repo],
            extra_secrets=extra_secrets,
            ses_identities=ses_identities,
            instance_type=ec2_instance_type,
            docker_version=docker_version,
            docker_compose_version=docker_compose_version,
            ami_id=ami_id,
        )
        Tags.of(ec2_instance).add("Name", "dagster-worker")
        Tags.of(ec2_instance).add("component", "ec2")
