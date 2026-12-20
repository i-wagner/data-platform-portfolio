from aws_cdk import (
    Duration,
    RemovalPolicy,
    aws_ec2 as ec2,
    aws_rds as rds,
    aws_secretsmanager as secretsmanager,
)
from constructs import Construct


class Rds(Construct):
    """Creates a managed PostgreSQL instance on RDS.

    Args:
        scope: Parent construct.
        construct_id: Logical ID within the CDK tree. Do not rename after first
            deploy; CloudFormation will delete and recreate the database,
            causing data loss.
        vpc: The VPC to place the RDS instance in.
        security_groups: Controls which resources can connect to this database.
        database_name: Name of the default database created on the instance.
        secret_name: Path in AWS Secrets Manager where the auto-generated
            credentials will be stored.
        secret_username: The master username for the Postgres instance.
        removal_policy: Controls what happens to the database when the CDK stack is
            destroyed. Use RemovalPolicy.RETAIN to keep the database (recommended
            for production), RemovalPolicy.SNAPSHOT to take a final snapshot, or
            RemovalPolicy.DESTROY to delete it permanently.
        allocated_storage: Initial disk size in GiB.
        instance_type (optional): The name of the compute and memory capacity for
            the instance. Defaults to "t3.micro".
        storage_type (optional): Storage type to use. Defaults to gp3.
        max_allocated_storage (optional): Upper bound for RDS storage autoscaling in
            GiB. RDS will automatically grow the disk up to this limit when it runs
            low. Defaults to 50.
        backup_retention_period (optional): How many days database backups should be
            retained. Defaults to 7.
        deletion_protection (optional): Enable deletion protection for database.
            If true, will be retained if the stack is removed.
        storage_encrypted (optional): Encrypt the database instance.
    """

    def __init__(
        self,
        scope: Construct,
        construct_id: str,
        vpc: ec2.Vpc,
        security_groups: list[ec2.SecurityGroup],
        database_name: str,
        secret_name: str,
        secret_username: str,
        removal_policy: RemovalPolicy,
        allocated_storage: int,
        instance_type: str = "t3.micro",
        storage_type: rds.StorageType = rds.StorageType.GP3,
        max_allocated_storage: int = 100,
        backup_retention_period: int = 7,
        deletion_protection: bool = True,
        storage_encrypted: bool = True,
    ) -> None:
        super().__init__(scope, construct_id)

        self._database_name = database_name
        self.instance = rds.DatabaseInstance(
            self,
            "RdsInstance",
            engine=rds.DatabaseInstanceEngine.postgres(
                version=rds.PostgresEngineVersion.VER_16,
            ),
            instance_type=ec2.InstanceType(instance_type),
            vpc=vpc,
            vpc_subnets=ec2.SubnetSelection(
                subnet_type=ec2.SubnetType.PUBLIC,
            ),
            security_groups=security_groups,
            database_name=database_name,
            credentials=rds.Credentials.from_generated_secret(
                secret_username,
                secret_name=secret_name,
            ),
            allocated_storage=allocated_storage,
            storage_type=storage_type,
            max_allocated_storage=max_allocated_storage,
            backup_retention=Duration.days(backup_retention_period),
            deletion_protection=deletion_protection,
            storage_encrypted=storage_encrypted,
            removal_policy=removal_policy,
        )

    @property
    def secret(self) -> secretsmanager.ISecret:
        """Returns database secret."""
        if self.instance.secret is None:
            raise ValueError("RDS instance was created without a secret")

        return self.instance.secret

    @property
    def database_name(self) -> str:
        """Return the name of the default database on the instance."""
        return self._database_name
