# CI IAM roles

IAM roles that GitHub Actions assume via OIDC to deploy Dagster and the CDK 
stack on AWS. No AWS access keys required; OIDC issues short-term credentials to
perform the desired actions.

Create or reuse the GitHub OIDC provider in an AWS account you control before
applying these example roles.

## Content

Two IAM roles are used: one for the CDK deployment and one for the Dagster
deployment. They have separate trust and permissions policies because each
deployment needs a different set of AWS actions.

- `trust.json`: who may assume the role. It is shared by both roles. Adjust its
repository, branch, and environment conditions to match the repository and
workflow environment you control.
- `cdk-permissions.json`: permission policies for the CDK role (what the role
can and cannot do on AWS). This role is assumed to deploy the CDK stack.
- `dagster-permissions.json`: permission policies for the Dagster role. This role is assumed to push Docker images to ECR and restart the Dagster containers
on EC2 via SSM. It mirrors  `dagster/deploy.sh` in terms of allowed actions.

## Applying

There is no workflow that creates the required IAM roles. They have to be created
manually by running these one-off commands:

```bash
# Create the CDK deploy role and attach a trust policy to it (i.e., define who
# the role can be assumed by, in this case by workflow runs whose token claims
# match the policy conditions)
aws iam create-role --role-name portfolio-example-cdk-ci \
  --assume-role-policy-document file://trust.json \
  --profile <sso-profile-for-aws-account>
# Grant the just created role to perform actions, required to deploy the CDK stack
aws iam put-role-policy --role-name portfolio-example-cdk-ci \
  --policy-name cdk-bootstrap-assume \
  --policy-document file://cdk-permissions.json \
  --profile <sso-profile-for-aws-account>

aws iam create-role --role-name portfolio-example-dagster-ci \
  --assume-role-policy-document file://trust.json \
  --profile <sso-profile-for-aws-account>
aws iam put-role-policy --role-name portfolio-example-dagster-ci \
  --policy-name dagster-deploy \
  --policy-document file://dagster-permissions.json \
  --profile <sso-profile-for-aws-account>
```

To change a permission policy, edit the file and re-run the matching `put-role-policy`. 

To change who may assume a role, edit `trust.json` and run 
`aws iam update-assume-role-policy` once per role, since both roles share the
same trust policy:

```bash
aws iam update-assume-role-policy --role-name portfolio-example-cdk-ci \
  --policy-document file://trust.json --profile <sso-profile-for-aws-account>
aws iam update-assume-role-policy --role-name portfolio-example-dagster-ci \
  --policy-document file://trust.json --profile <sso-profile-for-aws-account>
```

> [!WARNING]
> The live IAM roles are the source of truth, not these files. If someone
> edits a role in the console, or edits a file without re-running the command,
> nothing detects the drift.

> [!NOTE]
> These roles are created by hand rather than defined in the CDK stack, because 
> CI cannot deploy the stack that creates the credentials CI needs in order to 
> deploy.

To check what is actually deployed run:

```bash
aws iam get-role --role-name portfolio-example-cdk-ci \
--query 'Role.AssumeRolePolicyDocument' --profile <sso-profile-for-aws-account>
aws iam get-role-policy --role-name portfolio-example-cdk-ci \
--policy-name cdk-bootstrap-assume --profile <sso-profile-for-aws-account>
```

## Related configuration

The role ARNs are held in the repository variables `AWS_DEPLOY_ROLE_ARN` and
`AWS_DAGSTER_DEPLOY_ROLE_ARN`, consumed by `.github/workflows/cdk-deploy.yml`
and `.github/workflows/dagster-deploy.yml`.
