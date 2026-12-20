from aws_cdk import (
    aws_ec2 as ec2,
)
from constructs import Construct


class Network(Construct):
    """Network infrastructure for the data platform.

    Looks up the configured VPC and creates security groups for the
    Dagster EC2 instance and RDS. No new VPC is created.

    Args:
        scope: Parent construct.
        construct_id: Logical ID within the CDK tree.
        vpc_id: ID of the VPC to deploy into.
        vpn_egress_ips (optional): Public egress IPs. If provided, restricts
            connections to resources with those IPs, such as office networks or
            an organization's VPN.
    """

    def __init__(
        self,
        scope: Construct,
        construct_id: str,
        vpc_id: str,
        vpn_egress_ips: list[str] | None = None,
    ) -> None:
        super().__init__(scope, construct_id)

        self.vpc = ec2.Vpc.from_lookup(self, "Vpc", vpc_id=vpc_id)

        # Dagster EC2 security group
        self.dagster_sg = ec2.SecurityGroup(
            self,
            "DagsterSg",
            vpc=self.vpc,
            description="Dagster EC2 instance",
        )

        # RDS security group - reachable from Dagster EC2
        self.rds_sg = ec2.SecurityGroup(
            self,
            "RdsSg",
            vpc=self.vpc,
            description="RDS Postgres (Dagster metadata and data store)",
            allow_all_outbound=False,
        )
        self.rds_sg.add_ingress_rule(
            self.dagster_sg,
            ec2.Port.tcp(5432),
            "Postgres from Dagster EC2",
        )

        # Whitelist IPs via which Dagster and the analytical database can be
        # accessed from outside the VPC network
        if vpn_egress_ips:
            for ip in vpn_egress_ips:
                self.dagster_sg.add_ingress_rule(
                    ec2.Peer.ipv4(ip),
                    ec2.Port.tcp(3000),
                    "Dagster UI from organization network and VPN",
                )
                self.rds_sg.add_ingress_rule(
                    ec2.Peer.ipv4(ip),
                    ec2.Port.tcp(5432),
                    "Postgres from organization network and VPN",
                )
