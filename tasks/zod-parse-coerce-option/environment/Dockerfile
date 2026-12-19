FROM node:24-bookworm-slim

RUN apt-get update \
 && apt-get install -y --no-install-recommends git ca-certificates curl python3 \
 && rm -rf /var/lib/apt/lists/*
RUN git config --global user.email forge@hindsight-forge.local \
 && git config --global user.name hindsight-forge
ENV GIT_PAGER=cat PATH=/root/.nub/bin:$PATH NO_COLOR=1

WORKDIR /app
# Check out the pinned base commit, then replace upstream history with one snapshot
# commit, so later upstream commits (which may contain the feature) cannot leak in.
RUN git clone --quiet https://github.com/colinhacks/zod.git /app \
 && git checkout --quiet b500a2ee95134f81d74da7911d7378dd2853d042 \
 && rm -rf .git \
 && git init --quiet \
 && git add -A \
 && git commit --quiet -m "base b500a2ee95134f81d74da7911d7378dd2853d042"

RUN curl -fsSL https://raw.githubusercontent.com/nubjs/nub/0ae8783f1f93763c56dfc827892cfb679e8a0a77/install.sh | bash -s -- 0.8.3 && nub install --frozen-lockfile
