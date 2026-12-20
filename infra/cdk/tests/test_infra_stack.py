import json
from pathlib import Path

import aws_cdk as cdk
import pytest
from aws_cdk.assertions import Template
from stacks.infra_stack import InfraStack

CDK_DIR = Path(__file__).parents[1]
ENV_NAME = "portfolio-example"

# CloudFormation replaces a resource when its logical ID changes. For the RDS
# instance that means losing the database, so these IDs are pinned here
# deliberately: updating one should be a conscious decision, not a side effect.
#
# If you deliberately want to replace a resource and the tests below fail, please
# update the logical IDs of whatever resource you want to replace as part of
# your PR.
STATEFUL_LOGICAL_IDS = {
    "AWS::RDS::DBInstance": "PostgresRdsInstance69B1E1BB",
    "AWS::EC2::Instance": "Ec2Instance3A067A54",
    "AWS::S3::Bucket": "ClientDataExport87B50EFB",
}


@pytest.fixture(scope="module")
def template() -> Template:
    """Synthesize InfraStack using the production context."""
    context = dict(json.loads((CDK_DIR / "cdk.json").read_text())["context"])
    context.update(json.loads((CDK_DIR / "cdk.context.json").read_text()))
    # The Lambda assets bundle in Docker; the template doesn't depend on them.
    context["aws:cdk:bundling-stacks"] = []

    env_config = context[ENV_NAME]
    app = cdk.App(context=context)
    stack = InfraStack(
        app,
        "InfraStack",
        secret_name=env_config["secret_name"],
        dagster_secret_name=env_config["dagster_secret_name"],
        vpc_id=env_config["vpc_id"],
        vpn_egress_ips=env_config.get("vpn_egress_ips"),
        extra_secrets=env_config.get("extra_secrets"),
        ses_identities=env_config.get("ses_identities"),
        ec2_instance_type=env_config.get("ec2_instance_type"),
        jumpbox_sg_id=env_config.get("jumpbox_sg_id"),
        docker_version=env_config.get("docker_version"),
        docker_compose_version=env_config.get("docker_compose_version"),
        ami_id=env_config.get("ami_id"),
        rds_allocated_storage=env_config["rds_allocated_storage"],
        env=cdk.Environment(
            account=env_config["account"],
            region=env_config["region"],
        ),
    )

    return Template.from_stack(stack)


@pytest.mark.parametrize(("resource_type", "logical_id"), STATEFUL_LOGICAL_IDS.items())
def test_stateful_logical_id_is_stable(
    template: Template, resource_type: str, logical_id: str
) -> None:
    """Test whether a stateful resource's logical ID changed."""
    resources = template.find_resources(resource_type)

    assert logical_id in resources, (
        f"{resource_type} logical ID changed: expected {logical_id}, found "
        f"{sorted(resources)}. Deploying this replaces the resource."
    )


def test_rds_is_retained_and_protected(template: Template) -> None:
    """Test whether the RDS instance is protected against accidental drops."""
    rds = template.find_resources("AWS::RDS::DBInstance")[
        STATEFUL_LOGICAL_IDS["AWS::RDS::DBInstance"]
    ]

    assert rds["DeletionPolicy"] == "Retain"
    assert rds["Properties"]["DeletionProtection"] is True
