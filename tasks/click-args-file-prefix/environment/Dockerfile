FROM python:3.12-slim

RUN apt-get update \
 && apt-get install -y --no-install-recommends git ca-certificates less \
 && rm -rf /var/lib/apt/lists/*
RUN git config --global user.email forge@hindsight-forge.local \
 && git config --global user.name hindsight-forge
ENV GIT_PAGER=cat

WORKDIR /app
# Check out the pinned base commit, then replace upstream history with one snapshot
# commit, so later upstream commits (which may contain the feature) cannot leak in.
RUN git clone --quiet https://github.com/pallets/click.git /app \
 && git checkout --quiet cf19179e8e2fd54c601378cec9e0d21bb12b6fb1 \
 && rm -rf .git \
 && git init --quiet \
 && git add -A \
 && git commit --quiet -m "base cf19179e8e2fd54c601378cec9e0d21bb12b6fb1"

RUN pip install --no-cache-dir -e . pytest==8.4.1
