FROM dagster-base:latest

RUN uv pip install --system \
    dagster==1.13.1 \
    dagster-webserver==1.13.1  \
    dagster-postgres==0.29.1 \
    dagster-aws==0.29.1 \
    "SQLAlchemy<2.1"

ENV DAGSTER_HOME=/opt/dagster/dagster_home/
RUN mkdir -p $DAGSTER_HOME
COPY dagster/dagster.yaml dagster/workspace.yml $DAGSTER_HOME
WORKDIR $DAGSTER_HOME
