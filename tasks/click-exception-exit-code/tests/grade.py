"""Reward rule (participant guide): any regression (pass_to_pass) failure -> 0.0;
otherwise reward = share of fail_to_pass tests that pass. Missing tests count as failed."""
import json
import sys

outcomes = json.load(open(sys.argv[1]))
f2p = json.load(open(sys.argv[2]))
p2p = json.load(open(sys.argv[3]))
broken = [t for t in p2p if outcomes.get(t) != "passed"]
passed = [t for t in f2p if outcomes.get(t) == "passed"]
summary = {
    "p2p_total": len(p2p),
    "p2p_broken": broken[:50],
    "f2p_total": len(f2p),
    "f2p_passed": passed,
}
json.dump(summary, open("/logs/verifier/summary.json", "w"), indent=1)
reward = 0.0 if broken or not f2p else len(passed) / len(f2p)
print(f"{reward:.4f}")
