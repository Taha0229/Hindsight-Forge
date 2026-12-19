"""Vitest's JSON report -> the final outcome of every test, keyed `path::describe > test`.

With type checking on, vitest reports a test twice: once run, once type-checked, the second time
under a suite named after its file. Both fold into one id, which fails if either fails. Tests of a
file that does not load have no entry, so they count as failed.
"""
import json
import os
import sys

report_path, out_path, root = sys.argv[1], sys.argv[2], sys.argv[3].rstrip("/") + "/"
report = json.load(open(report_path)) if os.path.exists(report_path) else {}
rank = {"failed": 2, "passed": 1, "skipped": 0}
outcomes: dict[str, str] = {}
for test_file in report.get("testResults", []):
    path = test_file["name"].removeprefix(root)
    for result in test_file.get("assertionResults") or []:
        ancestors = list(result.get("ancestorTitles") or [])
        if ancestors and path.endswith(ancestors[0]):  # the type check's suite: the file itself
            ancestors = ancestors[1:]
        test_id = f"{path}::{' > '.join([*ancestors, result['title']])}"
        status = result["status"] if result["status"] in ("passed", "failed") else "skipped"
        if rank[status] >= rank.get(outcomes.get(test_id, "skipped"), 0):
            outcomes[test_id] = status
json.dump(outcomes, open(out_path, "w"), indent=0, sort_keys=True)
