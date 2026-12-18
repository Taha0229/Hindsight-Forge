FROM ${base_image}

RUN apt-get update \
 && apt-get install -y --no-install-recommends git ca-certificates ${system_packages} \
 && rm -rf /var/lib/apt/lists/*
RUN git config --global user.email forge@hindsight-forge.local \
 && git config --global user.name hindsight-forge
ENV GIT_PAGER=cat${env}

WORKDIR /app
# Check out the pinned base commit, then replace upstream history with one snapshot
# commit, so later upstream commits (which may contain the feature) cannot leak in.
RUN git clone --quiet ${repo_url} /app \
 && git checkout --quiet ${base_commit} \
 && rm -rf .git \
 && git init --quiet \
 && git add -A \
 && git commit --quiet -m "base ${base_commit}"

RUN ${install}
