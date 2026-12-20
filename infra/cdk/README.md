
# Surveyor data stack CDK

This folder contains the CDK resources for the survey data platform:
- Dagster for scheduling
- Postgres as the analytical database

Dagster runs on EC2; RDS hosts PostgreSQL and two databases:
- `dagster_metadata`: Dagster metadata database
- `survey_platform`: analytical database for survey data

## Stack components

### VPC

The stack looks up an existing VPC; it does not create a network.

RDS and the Dagster UI are reachable only from configured trusted network ranges.
RDS can be reached from the EC2 instance that hosts Dagster.

### RDS

The stack spins up a Postgres instance on RDS with two databases:
- `dagster_metadata`: Dagster metadata database; created as the default database during creation of the Postgres instance
- `survey_platform`: analytical database for survey data; created via a Lambda function (see below) during instance creation

The following user accounts are created for the Postgres instance:
- Admin: created with the Postgres instance; credentials are stored in AWS Secrets Manager.
- Service account: `dagster`, used by Dagster to connect to the instance for data loading.

As noted under `VPC`, the Postgres instance can be reached only from configured trusted network ranges or the Dagster host security group.

### EC2 instance

The stack creates one EC2 instance to host and run Dagster.

**Note:**
the version of machine image is pinned, so the EC2 instance does **not** receive
automatic updates. This is done to ensure reproducibility and prevent accidental
redeploys of the instance (happens whenever a new machine image is available,
even if the rest of the stack is unchanged)

### Lambda functions

Lambda functions are used for two purposes:
- `db_init`: initialise databases beyond what is created as a default during init of the Postgres instance
- `db_users`: created Postgres accounts beyond the standard admin account

### S3 buckets

- One bucket for storing Dagster compute logs
- One private bucket for data exports. Public access is blocked; the application can return presigned download links.

### Deploying manually

Configure an AWS profile for an account you control. The commands below use
`<aws-profile>` and the example CDK context; replace them with your own values.

```bash
cd infra/cdk
uv sync --locked

# Sanity check: does the CloudFormation template synthesize without errors?
uv run cdk synth -c env=portfolio-example

# Sanity check: what changes relative to the deployed stack?
uv run cdk diff InfraStack --profile <aws-profile> -c env=portfolio-example

# Deploy
uv run cdk deploy InfraStack --profile <aws-profile> -c env=portfolio-example
```

## Deploying

`.github/workflows/cdk-deploy.yml` is a manual-only example. It authenticates
to AWS via GitHub OIDC; see `infra/ci-iam/README.md` for the roles involved.
Configure the role, environment, and CDK context for an AWS account you control
before dispatching it from the Actions tab.

### Before merging

CI does **not** run `cdk diff`, so nothing automatically tells you whether a
change replaces a resource. Run it yourself and read the output:

```bash
cd infra/cdk
uv run cdk diff InfraStack --profile <aws-profile> -c env=portfolio-example
```

`tests/test_infra_stack.py` guards the narrower case of a resource's logical ID
changing, which is what CloudFormation uses to decide whether to replace rather
than update. It runs in CI and blocks the merge. It cannot catch replacements
caused by property changes (bumping `ami_id`, for example).

### Debugging

The Postgres instance has deletion protection and a retain removal policy. These
settings can complicate rollback after a failed stack update. Inspect the failed
resource and rollback state before changing deletion protection; removing that
protection can allow data-loss operations.

## Cost monitoring

All components are tagged, so they can be tracked through AWS' cost explorer
