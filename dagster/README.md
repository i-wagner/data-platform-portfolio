# Dagster

Home of Surveyor's Dagster deployment. 

Runs three containers: 
- a webserver (UI)
- a daemon (scheduling/sensors)
- user code (pipeline definitions in an isolated environment)

## Architecture

- **dagster-webserver**: serves the Dagster UI on port 3000
- **dagster-daemon**: runs schedules, sensors, and queued runs
- **dagster-user-code**: hosts pipeline definitions (assets, sensors, resources) for Surveyor data in an isolated environment

## Project structure

```
dagster/
├── base.Dockerfile                 # Base image: Python + uv (shared by all images)
├── dagster.Dockerfile              # Webserver/daemon image: Dagster core packages
├── docker-compose.yml              # Base service definitions across environments (Dagster webserver, daemon and user code)
├── docker-compose.override.yml     # Dev overrides: builds images for base services locally, enables hot reloading, local debugging, and provisions a Postgres instance for local dev
├── docker-compose.prod.yml         # Prod overrides: pulls pre-built images for base services from ECR repo
├── deploy.sh                       # Deploys Dagster on EC2 instance
├── entrypoint.sh                   # Populates env variables in Docker container from AWS Secret manager
├── dagster.yaml                    # Dagster instance config (storage, run launcher, etc.)
├── workspace.yml                   # Points Dagster at the user code gRPC server
├── .env.template                   # Local environment-variable template
└── survey_platform/               # User code — see survey_platform/README.md
```

## Local development

### Prerequisites

- Docker installation
- Create a dev environment on the destination to separate dev from prod assets (e.g., `dev_<name>`)
- Create a dev account that can only access the dev database (prevents accidentally altering prod)
- Copy `.env.template` to `.env` and fill in values
- Run `uv run dbt deps && DBT_PROFILES_DIR=profiles uv run dbt parse --target build`
in `dbt/`: definitions won't load without the dbt packages and manifest present.
See [Live reload](#live-reload).

When adding resources to Postgres (accounts, databases), please use the CDK
stack and redeploy, and note the ordering constraint under [Deploying](#deploying)
if the same change also touches Dagster.

### Running

There are two options for running Dagster locally for development. In both cases,
the Dagster UI will be served at http://localhost:3000. 

**Spin up the dev Docker container**

```bash
docker compose build dagster-base
docker compose up --build
```

The dev container is using a volume  mount and a dev Postgres instance as a 
metadata database, so data persist as long as the volume persists.

**Use a local Dagster development instance**

```bash
cd ./dagster/survey_platform
uv run --env-file ../.env dg dev  # Configure and pass your Dagster env variables into the dev environment
```

This command uses Dagster's CLI to spin up a local dev instance. Unlike with the
Docker container, the dev instance is using an in-memory SQLite instance for 
metadata, which does **not** persist.

The Dagster development instance can use your machine's local network directly.
This is useful when a source database is reachable only through a tunnel on the
host and the tunnel has not been shared with the Docker container.

> [!WARNING]
> Don't use a local Dagster dev instance for performance benchmarks if you are
> using a tunnel to connect to a data source. In this case, data has to be routed
> through the tunnel, so the loading process will always be slower compared to
> when it runs on the actual box.

### Live reload

`docker-compose.override.yml` mounts `survey_platform/src/` into the user code 
container. Code changes are picked up without rebuilding the iamge. After 
changing assets or definitions, click "Reload" in the Dagster UI.

Because the `../dbt` mount replaces `/opt/dbt`, it also hides the
`dbt_packages/` and `target/manifest.json` that `survey_platform.Dockerfile` builds
into the image. The code server reads your local copies instead, which is why
`dbt deps` and `dbt parse` have to have been run on the host first.

`DbtProjectComponent` can regenerate a missing manifest, but only under the
`dagster dev` CLI, which sets `DAGSTER_IS_DEV_CLI`. The dev container runs
`dagster code-server start`, so that never fires here.

Live reload is a dev only feature, and does NOT work in production.

### Environment variables

Environment variables are populated from a .env file. Please run `cp .env.template .env`
and populate the resulting `.env` with the necessary secrets.

### Debugging

The dev compose starts the user code server with debugpy on port 5678. Attach 
your IDE to `localhost:5678` to set breakpoints in your pipeline code.

In VS Code, add this launch configuration:

```json
{
    "name": "Attach to Dagster",
    "type": "debugpy",
    "request": "attach",
    "connect": {
        "host": "localhost",
        "port": 5678
    },
    "pathMappings": [
        {
            "localRoot": "${workspaceFolder}/dagster/survey_platform/src",
            "remoteRoot": "/opt/dagster/app"
        }
    ]
}
```

## Production

Production runs on EC2 with RDS. Images are pre-built, pushed to ECR, and pulled
on the EC2 instance.

### Deploying

> [!IMPORTANT]
> Dagster runs on the EC2 instance created by the CDK stack, so the stack must
> be deployed first. See the `infra/cdk` folder for details.
>
> Both example workflows are manual-only. Deploy the CDK stack before Dagster
> when a change needs new infrastructure.

To deploy manually run:

```bash
cd ./dagster/
DRY_RUN=false ./deploy.sh
```

`.github/workflows/dagster-deploy.yml` is a manual-only example. It authenticates
via GitHub OIDC (see `infra/ci-iam/README.md`) and runs from the Actions tab after
you configure its role and environment settings.

Running `deploy.sh` by hand, as above, still works and is the fallback if the
workflow is unavailable. Note it defaults to a dry run; `DRY_RUN=false` is
required for a real deploy.

Either way, a deploy recreates the containers and causes a brief Dagster
downtime. Any change to Dagster itself or to Dagster assets needs one.

Dagster is deployed on port `3000`; after deployment is complete, you can access
it via `<ec2-public-ip>:3000`. To obtain the public IP of the EC2 instance, either
check the AWS console or run:

```bash
aws ec2 describe-instances \
  --profile <aws-profile> \
  --filters "Name=instance-state-name,Values=running" \
  --query "Reservations[*].Instances[*].{IP:PublicIpAddress,ID:InstanceId,Tags:Tags}" \
  --output json
```

You need to be on the authorized network (for example, the VPN) to access the Dagster UI.

### Environment variables

Dagster does not come with a built-in secrets manager (like Airflow), but uses
environment variables from its Docker container to, for example, access data
sources and destinations.

There are two routes via which environment variables are set in the Docker container:
- `/dagster/docker-compose.prod.yml`: defines the names of AWS Secrets with 
relevant secret values and some general purpose, non-secret environment variables
(like the AWS region or the compute bucket for Dagster logs).
- `entrypoint.sh`: parses the AWS secrets, as named in `/dagster/docker-compose.prod.yml`,
extracts the secret values from them and ingests them as environment variables
into the Docker container. This route is used to ingest actual secrets, like
passwords, into the Docker container.

`/dagster/docker-compose.prod.yml` specifies names of two types of AWS Secrets:
- Secrets that were created by another process (e.g., RDS secrets that CDK 
generated during deployment)
- A general purpose secret such as `portfolio-example/orchestration/environment` that 
stores all user-defined secrets, like source and destination definitions for dlt,
and API credentials.

**Initial setup (when starting with a fresh deployment):**
- Create the general purpose AWS secret and populate it with all secrets that
you are using within Dagster
- In `infra/cdk/cdk.json`, under `extra_secrets`, list every AWS Secret the EC2 instance 
needs to read. This grants the instance (which hosts Dagster's Docker containers) 
read rights on those secrets.
- Deploy CDK
- Add the names of all AWS Secrets that you want EC2 to read to `docker-compose.prod.yml`:
this will create an environment variable with the secret name, which will be 
used during Dagster deployment to fetch secret values from AWS Secrets Manager
- Check `entrypoint.sh`: this is the entrypoint for the Docker container, and is
used to ingest relevant secrets from AWS Secrets Manager into it. It already 
calls `load_secret_env` for the general purpose secret, you only need to edit it
if you added separately created secrets above.
- Deploy Dagster so it can parse the AWS Secrets and inject them into the Docker 
container that runs Dagster
- Document required variable names in `.env.template`. Do not put secret values there.

**Adding a new secret:**
- To add a new secret, simply add it to your general purpose secret in AWS Secrets Manager
and re-deploy Dagster. `entrypoint.sh` has a utility function `load_secret_env`
that takes a secret name as input, parses all secret values in the secret, and
ingests them as environment variables into Dagster's Docker container. For example, 
`load_secret_env "$APP_SECRET_NAME"` will parse the AWS Secret "APP_SECRET_NAME" 
and ingest all its secret values as environment variables into the Docker container. 
"APP_SECRET_NAME" is a secret name, as defined in `docker-compose.prod.yml`.
- If your secret values exist in another secret, you will need to call `fetch_secret` 
(you want to ingest only specific secret values from the secret) or `load_secret_env` 
(you want to ingest all secrets from a secret) with the name of your secret as input
in `entrypoint.sh`. For example, `s=$(fetch_secret "$DAGSTER_SECRET_NAME")` will 
fetch all secret values from a secret and store them in a variable `s`. Entries 
in `s` can then be exported as environment variables, e.g., `export DAGSTER_PG_HOST=$(field "$s" host)`.

**Migrating an existing deployment to a new secret:**
- Create and populate the new secret first
- Add the new name to `infra/cdk/cdk.json` while KEEPING the old one for this release,
so the app can be rolled back without also rolling back CDK
- Merge that as its own pull request, so the CDK deploy completes before Dagster
is redeployed
- Then merge the Dagster change that consumes the secret
- Remove the old secret name from `extra_secrets` in a follow-up release

**NOTE** `fetch_secret` and `load_secret_env` abort the container entrypoint if a
named secret does not exist, is unreadable, or is not a JSON object. `deploy.sh`
catches this before touching the running deployment: it runs the entrypoint once
in a throwaway container (`run --rm ... --validate`) after pulling images and
before `up -d`. A bad secret fails the deploy with the underlying error, and the
currently running containers keep serving.

Conversely, a secret that is a valid JSON object but empty (`{}`) or missing keys
does NOT abort: `load_secret_env` exports whatever is present and returns
successfully. Dagster then starts with those variables unset and fails later, at
asset runtime. Verify the secret's contents, not just its existence.
