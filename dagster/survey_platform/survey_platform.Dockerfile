FROM dagster-base:latest

WORKDIR /opt/dagster/app/

COPY dagster/survey_platform/pyproject.toml dagster/survey_platform/uv.lock ./

# Copy `config.toml` and point dlt at it
COPY dagster/survey_platform/.dlt/config.toml /opt/dagster/app/.dlt/config.toml
ENV DLT_PROJECT_DIR=/opt/dagster/app

# Install into the systems Python environment, otherwise volume mount from 
# the dev environment (and hot reloading) won't work
RUN uv export --frozen --no-dev --no-editable > requirements.txt && \
    uv pip install --system -r requirements.txt && \
    rm requirements.txt

COPY dagster/survey_platform/src/survey_platform ./src/survey_platform/
COPY dbt /opt/dbt/
ENV DBT_PROJECT_DIR=/opt/dbt

# Vendor packages and compile manifest.json at build time so the code server
# never parses dbt on load
RUN cd /opt/dbt && \
    dbt deps && \
    dbt parse --profiles-dir /opt/dbt/profiles --target build

WORKDIR /opt/dagster/app/src
