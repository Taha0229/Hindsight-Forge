"""pytest plugin: record the final outcome of every test node id as JSON."""
import json
import os

_outcomes: dict[str, str] = {}


def pytest_runtest_logreport(report):
    prev = _outcomes.get(report.nodeid)
    if report.failed:
        _outcomes[report.nodeid] = "failed"
    elif report.when == "call" and prev != "failed":
        _outcomes[report.nodeid] = "passed" if report.passed else "skipped"
    elif report.skipped and prev is None:
        _outcomes[report.nodeid] = "skipped"


def pytest_sessionfinish(session):
    with open(os.environ.get("OUTCOMES_JSON", "/logs/verifier/outcomes.json"), "w") as f:
        json.dump(_outcomes, f, indent=0, sort_keys=True)
