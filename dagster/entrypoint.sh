#!/bin/bash
set -euo pipefail

fetch_secret() {
    aws secretsmanager get-secret-value \
        --secret-id "$1" \
        --region "$AWS_REGION" \
        --query SecretString \
        --output text
}
field() { echo "$1" | jq -r ".$2"; }

load_secret_env() {
    local json key value
    json=$(fetch_secret "$1")

    if ! jq -e 'type == "object"' <<<"$json" >/dev/null 2>&1; then
        echo "Secret $1 is not a JSON object" >&2
        return 1
    fi

    while IFS= read -r key; do
        value=$(jq -r --arg k "$key" '.[$k]' <<<"$json")
        case "$key" in
            PATH|HOME|SHELL|LD_*|PYTHON*|AWS_*)
                echo "Refusing to override $key from $1" >&2
                continue
                ;;
        esac
        if [[ ! "$key" =~ ^[A-Za-z_][A-Za-z0-9_]*$ ]]; then
            echo "Skipping invalid env var name in $1" >&2
            continue
        fi
        export "$key=$value"
    done < <(jq -r 'to_entries[] | select(.value != null) | .key' <<<"$json")
}

# Any secret that needs to be ingested into the Dagster environment (e.g., data 
# export into S3, Slack alerting, data retrieval from the survey application)
if [[ -n "${APP_SECRET_NAME:-}" ]]; then
    load_secret_env "$APP_SECRET_NAME"
fi

# Dagster metadata database
if [[ -n "${DAGSTER_SECRET_NAME:-}" ]]; then
    s=$(fetch_secret "$DAGSTER_SECRET_NAME")
    export DAGSTER_PG_HOST=$(field "$s" host)
    export DAGSTER_PG_PORT=$(field "$s" port)
    export DAGSTER_PG_USER=$(field "$s" username)
    export DAGSTER_PG_PASSWORD=$(field "$s" password)
    export DAGSTER_PG_DB=dagster_metadata
fi

# Source secrets (where Dagster is pulling data from, such as a source PostgreSQL database)
if [[ -n "${SRC_SURVEY_PLATFORM_SECRET_NAME:-}" ]]; then
    s=$(fetch_secret "$SRC_SURVEY_PLATFORM_SECRET_NAME")
    export SOURCES__LOADS__CREDENTIALS__DRIVERNAME=postgresql
    export SOURCES__LOADS__CREDENTIALS__HOST=$(field "$s" host)
    export SOURCES__LOADS__CREDENTIALS__PORT=$(field "$s" port)
    export SOURCES__LOADS__CREDENTIALS__USERNAME=$(field "$s" username)
    export SOURCES__LOADS__CREDENTIALS__PASSWORD=$(field "$s" password)
    export SOURCES__LOADS__CREDENTIALS__DATABASE=survey_platform
fi

# Destination secrets (where Dagster loads data into)
if [[ -n "${DEST_SECRET_NAME:-}" ]]; then
    s=$(fetch_secret "$DEST_SECRET_NAME")
    export DESTINATION__POSTGRES__CREDENTIALS__HOST=$(field "$s" host)
    export DESTINATION__POSTGRES__CREDENTIALS__PORT=$(field "$s" port)
    export DESTINATION__POSTGRES__CREDENTIALS__USERNAME=$(field "$s" username)
    export DESTINATION__POSTGRES__CREDENTIALS__PASSWORD=$(field "$s" password)
    export DESTINATION__POSTGRES__CREDENTIALS__DATABASE=survey_platform
fi

# Loading above already aborts on a missing/unreadable/non-object secret.
# Reaching this point means every secret resolved.
if [[ "${1:-}" == "--validate" ]]; then
    echo "Secret validation OK"
    exit 0
fi

exec "$@"
