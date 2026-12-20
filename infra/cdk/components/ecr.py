from aws_cdk import RemovalPolicy, aws_ecr as ecr
from constructs import Construct


class Ecr(Construct):
    """Creates ECR repositories for Dagster images.

    Args:
        scope: Parent construct.
        construct_id: Logical ID within the CDK tree.
    """

    def __init__(
        self,
        scope: Construct,
        construct_id: str,
    ) -> None:
        super().__init__(scope, construct_id)

        self.dagster_repo = ecr.Repository(
            self,
            "DagsterRepo",
            repository_name="dagster",
            lifecycle_rules=[ecr.LifecycleRule(max_image_count=10)],
            removal_policy=RemovalPolicy.RETAIN,
        )

        self.user_code_repo = ecr.Repository(
            self,
            "SurveyApplicationUserCodeRepo",
            repository_name="dagster-user-code",
            lifecycle_rules=[ecr.LifecycleRule(max_image_count=10)],
            removal_policy=RemovalPolicy.RETAIN,
        )
