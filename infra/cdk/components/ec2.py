from aws_cdk import (
    Stack,
    aws_ec2 as ec2,
    aws_ecr as ecr,
    aws_iam as iam,
    aws_s3 as s3,
    aws_secretsmanager as secretsmanager,
)
from constructs import Construct

from .rds import Rds


class Ec2(Construct):
    """Creates an EC2 instance for Dagster.

    Args:
        scope: Parent construct.
        construct_id: Logical ID within the CDK tree.
        vpc: The VPC to place the instance in.
        security_group: Security group for the instance.
        jumpbox_sg_id: Security group ID of an authorized jumpbox for database access.
        database: The Rds construct with the Dagster metadata database.
        compute_logs_bucket: S3 bucket for Dagster compute logs.
        data_export_bucket: S3 bucket for data exports/sharing with external parties.
        ecr_repos: ECR repositories the instance is allowed to pull from.
        extra_secrets: additional secrets that this EC2 instance should be granted access rights to.
        ses_identities: list of email addresses/domains that AWS SES can send emails from. Each entry must be verified on AWS end.
        docker_version: pinned version for Docker engine.
        docker_compose_version: pinned version for docker-compose.
        ami_id: pinned version for EC2 machine image.
        instance_type (optional): EC2 instance class. Defaults to "t3.micro".
        volume_size_gb (optional): Root EBS volume size in GiB. Defaults to 30.
    """

    def __init__(
        self,
        scope: Construct,
        construct_id: str,
        vpc: ec2.Vpc,
        security_group: ec2.SecurityGroup,
        jumpbox_sg_id: str | None,
        database: Rds,
        compute_logs_bucket: s3.Bucket,
        data_export_bucket: s3.Bucket,
        ecr_repos: list[ecr.Repository],
        extra_secrets: list[str] | None,
        ses_identities: list[str] | None,
        docker_version: str,
        docker_compose_version: str,
        ami_id: str,
        instance_type: str = "t3.micro",
        volume_size_gb: int = 30,
    ) -> None:
        super().__init__(scope, construct_id)

        role = iam.Role(
            self,
            "Role",
            assumed_by=iam.ServicePrincipal("ec2.amazonaws.com"),
            managed_policies=[
                iam.ManagedPolicy.from_aws_managed_policy_name(
                    "AmazonSSMManagedInstanceCore"
                ),
            ],
        )

        database.secret.grant_read(role)
        for arn in extra_secrets or []:
            secretsmanager.Secret.from_secret_name_v2(
                self, arn.lstrip("/"), arn
            ).grant_read(role)
        compute_logs_bucket.grant_read_write(role)
        data_export_bucket.grant_read_write(role)
        for repo in ecr_repos:
            repo.grant_pull(role)

        if ses_identities:
            stack = Stack.of(self)

            ses_resources = [
                stack.format_arn(
                    service="ses", resource="identity", resource_name=identity
                )
                for identity in ses_identities
            ]
            # Application SES configuration set
            ses_resources.append(
                stack.format_arn(
                    service="ses",
                    resource="configuration-set",
                    resource_name="ApplicationSES*",
                )
            )

            role.add_to_policy(
                iam.PolicyStatement(
                    actions=["ses:SendEmail", "ses:SendRawEmail"],
                    resources=ses_resources,
                )
            )

        user_data = ec2.UserData.for_linux()
        user_data.add_commands(
            "yum update -y",
            f"yum install -y docker-{docker_version}",
            "systemctl enable docker && systemctl start docker",
            f"curl -L https://github.com/docker/compose/releases/download/v{docker_compose_version}/docker-compose-$(uname -s)-$(uname -m) -o /usr/local/bin/docker-compose",
            "chmod +x /usr/local/bin/docker-compose",
        )

        self.ec2 = ec2.Instance(
            self,
            "Ec2Instance",
            vpc=vpc,
            vpc_subnets=ec2.SubnetSelection(
                subnet_type=ec2.SubnetType.PUBLIC,
            ),
            instance_type=ec2.InstanceType(instance_type),
            machine_image=ec2.MachineImage.generic_linux(
                {
                    Stack.of(self).region: ami_id,
                }
            ),
            security_group=security_group,
            role=role,
            user_data=user_data,
            block_devices=[
                ec2.BlockDevice(
                    device_name="/dev/xvda",
                    volume=ec2.BlockDeviceVolume.ebs(
                        volume_size_gb,
                        volume_type=ec2.EbsDeviceVolumeType.GP3,
                    ),
                ),
            ],
        )

        if jumpbox_sg_id:
            jumpbox_sg = ec2.SecurityGroup.from_security_group_id(
                self, "JumpboxSg", jumpbox_sg_id
            )
            self.ec2.add_security_group(jumpbox_sg)
