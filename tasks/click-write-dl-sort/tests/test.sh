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
cp /tests/test_feature_*.py /app/tests/
PYTHONPATH=/tests OUTCOMES_JSON=/logs/verifier/outcomes.json \
  python -m pytest -p no:cacheprovider -q --continue-on-collection-errors -p outcomes_plugin tests > /logs/verifier/pytest.log 2>&1
python /tests/grade.py /logs/verifier/outcomes.json /tests/fail_to_pass.json /tests/pass_to_pass.json > /logs/verifier/reward.txt
cat /logs/verifier/reward.txt
