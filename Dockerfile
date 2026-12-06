# Hindsight Forge in a container. The pipeline builds images and runs tests with the host's
# Docker (mounted socket), so mount the project at the same path it has on the host:
#   docker build -t hindsight-forge .
#   docker run --rm -it --env-file .env -v /var/run/docker.sock:/var/run/docker.sock \
#     -v "$PWD":"$PWD" -w "$PWD" hindsight-forge run
FROM python:3.12-slim

RUN apt-get update && apt-get install -y --no-install-recommends git ca-certificates \
    && rm -rf /var/lib/apt/lists/* \
    && git config --system --add safe.directory '*'
COPY --from=docker:29-cli /usr/local/bin/docker /usr/local/bin/docker
COPY --from=docker:29-cli /usr/local/libexec/docker/cli-plugins /usr/local/libexec/docker/cli-plugins
COPY --from=ghcr.io/astral-sh/uv:0.9.18 /uv /uvx /usr/local/bin/

# Dependencies (Harbor 0.25 included) live in the image; the project comes from the mounted folder.
ENV UV_PROJECT_ENVIRONMENT=/opt/venv UV_LINK_MODE=copy PYTHONDONTWRITEBYTECODE=1 PATH=/opt/venv/bin:$PATH
COPY pyproject.toml uv.lock /build/
RUN cd /build && uv sync --frozen --no-install-project --no-dev

ENTRYPOINT ["uv", "run", "--frozen", "--no-dev", "hindsight-forge"]
CMD ["--help"]
