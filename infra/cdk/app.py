"""Synthesize the CloudFormation template."""

import aws_cdk as cdk
from stacks.infra_stack import InfraStack

app = cdk.App()
env_name = app.node.try_get_context("env")

if not env_name:
    raise ValueError(
        "Please provide an environment name to the CDK deployment via -c env=<ENV_NAME>"
    )

env_config = app.node.try_get_context(env_name)

if not env_config:
    raise ValueError(f"Could not find environment {env_name}")

required_keys = [
    "account",
    "region",
    "secret_name",
    "dagster_secret_name",
    "vpc_id",
    "rds_allocated_storage",
]
missing = [key for key in required_keys if not env_config.get(key)]
if missing:
    keys = ", ".join(f"'{k}'" for k in missing)
    raise ValueError(
        f"Missing mandatory parameters {keys}. Please check your `cdk.json`."
    )

env = cdk.Environment(
    account=env_config["account"],
    region=env_config["region"],
)

InfraStack(
    app,
    "InfraStack",
    secret_name=env_config["secret_name"],
    dagster_secret_name=env_config["dagster_secret_name"],
    vpc_id=env_config["vpc_id"],
    vpn_egress_ips=env_config.get("vpn_egress_ips"),
    extra_secrets=env_config.get("extra_secrets"),
    ses_identities=env_config.get("ses_identities"),
    ec2_instance_type=env_config.get("ec2_instance_type"),
    rds_allocated_storage=env_config.get("rds_allocated_storage"),
    jumpbox_sg_id=env_config.get("jumpbox_sg_id"),
    docker_version=env_config.get("docker_version"),
    docker_compose_version=env_config.get("docker_compose_version"),
    ami_id=env_config.get("ami_id"),
    env=env,
)
app.synth()
