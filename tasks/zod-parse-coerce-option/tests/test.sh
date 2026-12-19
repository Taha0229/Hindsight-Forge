#!/bin/bash
# Runs in a fresh copy of the task environment (pristine repo at base_commit).
# Only the agent's changes under the source folders (collected as a patch by the
# verifier.collect hook in task.toml) are applied before grading.
set -u
mkdir -p /logs/verifier
cd /app
PATCH=/logs/artifacts/agent.patch
if [ -s "$PATCH" ]; then
  if ! git apply --whitespace=nowarn "$PATCH"; then
    echo "agent patch does not apply cleanly" > /logs/verifier/error.txt
    echo 0 > /logs/verifier/reward.txt
    exit 0
  fi
fi
cp /tests/feature-*.test.ts /app/packages/zod/src/v4/classic/tests/
nub exec --node vitest run --project zod --testTimeout=60000 --hookTimeout=60000 --reporter=default --reporter=json --outputFile.json=/logs/verifier/vitest.json > /logs/verifier/test.log 2>&1
python3 /tests/vitest_outcomes.py /logs/verifier/vitest.json /logs/verifier/outcomes.json /app
python3 /tests/grade.py /logs/verifier/outcomes.json /tests/fail_to_pass.json /tests/pass_to_pass.json > /logs/verifier/reward.txt
cat /logs/verifier/reward.txt
