# Common base image, shared across application user code and Dagster
# Needs to be build before the user code and Dagster images
ARG PYTHON_VERSION=3.13-slim
ARG UV_VERSION=0.11.6

# Use `slim` to get rid of a bunch of unneeded Python build tools, compilers, libraries
FROM ghcr.io/astral-sh/uv:${UV_VERSION} AS uv
FROM python:${PYTHON_VERSION}

COPY --from=uv /uv /usr/local/bin/uv

# Packages needed to set env variables in EC2 instance
RUN apt-get update && apt-get install -y --no-install-recommends \
    jq \
    awscli \
    && rm -rf /var/lib/apt/lists/*

# Copy entrypoint to initialise environment variables
COPY dagster/entrypoint.sh /entrypoint.sh
RUN chmod +x /entrypoint.sh
ENTRYPOINT ["/entrypoint.sh"]
