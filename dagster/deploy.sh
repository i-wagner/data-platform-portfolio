#!/usr/bin/env bash
# Usage:
#   ./deploy.sh                     # dry run (default) - uses local moto + registry
#   DRY_RUN=false ./deploy.sh       # real deploy to AWS
#   USER_CODE_ONLY=true ./deploy.sh # user-code only deploy; e.g., when only dbt or Python code was changed
#
# Dry run spins up:
#   - moto server (fake AWS) on localhost:4566
#   - local Docker registry on localhost:5001
set -euo pipefail

DRY_RUN="${DRY_RUN:-true}" # Execute a dry run by default
USER_CODE_ONLY="${USER_CODE_ONLY:-false}" # Build and deploy everything by default

if [[ "$DRY_RUN" == "true" ]]; then
    echo "Dry run!"
    echo "Starting moto server" ...
    docker rm -f moto-server 2>/dev/null || true
    docker run --rm -d \
        -p 4566:5000 \
        -e MOTO_PORT=5000 \
        --name moto-server \
        motoserver/moto:latest
    
    echo "Starting local Docker registry ..."
    docker rm -f local-registry 2>/dev/null || true
    docker run --rm -d \
        -p 5001:5000 \
        --name local-registry \
        registry:2
    
    echo "Waiting for moto ..."
    until curl -sf http://localhost:4566 > /dev/null 2>&1; do sleep 1; done

    export AWS_ACCESS_KEY_ID=test
    export AWS_SECRET_ACCESS_KEY=test
    export AWS_DEFAULT_REGION=eu-west-2
    export AWS_ENDPOINT_URL=http://localhost:4566

    # Create fake AWS resources for dry run
    aws ecr create-repository --repository-name dagster > /dev/null 2>&1 || true
    aws ecr create-repository --repository-name dagster-user-code > /dev/null 2>&1 || true
    INSTANCE_ID=$(aws ec2 run-instances \
        --image-id ami-12345678 \
        --instance-type t3.micro \
        --query 'Instances[0].InstanceId' \
        --output text)
    aws ec2 create-tags \
        --resources "$INSTANCE_ID" \
        --tags Key=aws:cloudformation:stack-name,Value=InfraStack
    
    export ECR_REGISTRY="localhost:5001"
    export ECR_DAGSTER_URI="localhost:5001/dagster"
    export ECR_USER_CODE_URI="localhost:5001/dagster-user-code"
fi

if [[ -z "${CI:-}" ]]; then
    export AWS_PROFILE=${AWS_PROFILE:-portfolio-example}
fi
AWS_REGION="${AWS_REGION:-eu-west-2}"
if [[ "$DRY_RUN" != "true" && -z "${ECR_REGISTRY:-}" && -z "${AWS_ACCOUNT_ID:-}" ]]; then
    echo "Set ECR_REGISTRY or AWS_ACCOUNT_ID before a live deployment." >&2
    exit 1
fi
ECR_REGISTRY="${ECR_REGISTRY:-${AWS_ACCOUNT_ID}.dkr.ecr.${AWS_REGION}.amazonaws.com}"
ECR_DAGSTER_URI="${ECR_DAGSTER_URI:-${ECR_REGISTRY}/dagster}"
ECR_USER_CODE_URI="${ECR_USER_CODE_URI:-${ECR_REGISTRY}/dagster-user-code}"
TAG="${GITHUB_SHA:-$(git rev-parse --short HEAD)}"

DAGSTER_DIR="$(cd "$(dirname "$0")" && pwd)"

# Build and push images
echo "Logging into ECR ..."
aws ecr get-login-password --region "$AWS_REGION" \
    | docker login --username AWS --password-stdin "$ECR_REGISTRY"

echo "Building images (tag: $TAG) ..."
docker build --platform linux/amd64 -f "${DAGSTER_DIR}/base.Dockerfile" \
    -t dagster-base:latest "${DAGSTER_DIR}/.."
if [[ "$USER_CODE_ONLY" != "true" ]]; then
    docker build --platform linux/amd64 -f "${DAGSTER_DIR}/dagster.Dockerfile" \
        -t "${ECR_DAGSTER_URI}:${TAG}" "${DAGSTER_DIR}/.."
fi
docker build --platform linux/amd64 -f "${DAGSTER_DIR}/survey_platform/survey_platform.Dockerfile" \
    -t "${ECR_USER_CODE_URI}:${TAG}" "${DAGSTER_DIR}/.."

echo "Pushing images ..."
if [[ "$USER_CODE_ONLY" == "true" ]]; then
    SERVICES="dagster-user-code"
else
    docker push "${ECR_DAGSTER_URI}:${TAG}"
    SERVICES="dagster-webserver dagster-daemon dagster-user-code"
fi
docker push "${ECR_USER_CODE_URI}:${TAG}"

# Deploy via SSM
echo "Finding EC2 instance ..."
INSTANCE_ID=$(aws ec2 describe-instances \
    --region "$AWS_REGION" \
    --filters \
        "Name=tag:aws:cloudformation:stack-name,Values=InfraStack" \
        "Name=instance-state-name,Values=running" \
    --query "Reservations[0].Instances[0].InstanceId" \
    --output text)

if [[ -z "${CI:-}" ]]; then
    echo "Deploying to ${INSTANCE_ID}. Continue? [y/N]"
    read -r CONFIRM
    [[ "$CONFIRM" =~ ^[Yy]$ ]] || exit 0
else
    echo "Deploying to ${INSTANCE_ID} ..."
fi

# Base64-encode the Docker compose files so they can be safely passed through SSM
COMPOSE_YML_B64=$(base64 < "${DAGSTER_DIR}/docker-compose.yml" | tr -d '\n')
COMPOSE_PROD_YML_B64=$(base64 < "${DAGSTER_DIR}/docker-compose.prod.yml" | tr -d '\n')

# Build remote script and Base64-encode it for transfer
REMOTE_SCRIPT=$(cat <<SCRIPT
#!/bin/bash
set -euo pipefail
source /etc/environment
aws ecr get-login-password --region ${AWS_REGION} \
    | docker login --username AWS --password-stdin ${ECR_REGISTRY}
mkdir -p /opt/dagster
echo "${COMPOSE_YML_B64}" | base64 -d > /opt/dagster/docker-compose.yml
echo "${COMPOSE_PROD_YML_B64}" | base64 -d > /opt/dagster/docker-compose.prod.yml
ECR_URI=${ECR_DAGSTER_URI} ECR_USER_CODE_URI=${ECR_USER_CODE_URI} TAG=${TAG} \
  docker-compose -f /opt/dagster/docker-compose.yml -f /opt/dagster/docker-compose.prod.yml pull ${SERVICES}
ECR_URI=${ECR_DAGSTER_URI} ECR_USER_CODE_URI=${ECR_USER_CODE_URI} TAG=${TAG} \
  docker-compose -f /opt/dagster/docker-compose.yml -f /opt/dagster/docker-compose.prod.yml \
  run --rm --no-deps -T dagster-user-code --validate </dev/null
ECR_URI=${ECR_DAGSTER_URI} ECR_USER_CODE_URI=${ECR_USER_CODE_URI} TAG=${TAG} \
  docker-compose -f /opt/dagster/docker-compose.yml -f /opt/dagster/docker-compose.prod.yml \
  up --remove-orphans --force-recreate -d --no-deps ${SERVICES}
SCRIPT
)
SCRIPT_B64=$(printf '%s' "$REMOTE_SCRIPT" | base64 | tr -d '\n')

COMMAND_ID=$(aws ssm send-command \
    --region "$AWS_REGION" \
    --instance-ids "$INSTANCE_ID" \
    --document-name "AWS-RunShellScript" \
    --parameters "commands=[\"echo '${SCRIPT_B64}' | base64 -d | bash\"]" \
    --query "Command.CommandId" \
    --output text)

echo "Waiting for deployment to complete ..."
while true; do
    STATUS=$(aws ssm get-command-invocation \
        --region "$AWS_REGION" \
        --command-id "$COMMAND_ID" \
        --instance-id "$INSTANCE_ID" \
        --query "Status" \
        --output text 2>/dev/null || echo "Pending")
    case "$STATUS" in
        Success)
            break
            ;;
        Failed|Cancelled|TimedOut)
            echo "Deploy failed with status: $STATUS";
            aws ssm get-command-invocation \
                --region "$AWS_REGION" \
                --command-id "$COMMAND_ID" \
                --instance-id "$INSTANCE_ID" \
                --query "StandardErrorContent" \
                --output text \
                --no-cli-pager
            exit 1
            ;;
        *)
            echo "  $STATUS...";
            sleep 10
            ;;
    esac
done

aws ssm get-command-invocation \
  --region "$AWS_REGION" \
  --command-id "$COMMAND_ID" \
  --instance-id "$INSTANCE_ID" \
  --query "StandardOutputContent" \
  --output text \
  --no-cli-pager

echo "Deploy complete"
