"""Working copies of the target on the host, and everything that runs them in Docker.

S₀ is the base image. S₁ (or any other version: a mutant, a solver's attempt) is a
working copy mounted over `/app` in a container of that image; the editable install
points at `/app/src`, so the mounted code is what runs.
"""

import json
import re
import shlex
import shutil
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from hindsight_forge.config import RUNS_DIR
from hindsight_forge.states import Target
from hindsight_forge.utils import run

TEMPLATES = Path(__file__).parent / "templates"
SCRATCH_DIR = RUNS_DIR / "tmp"
NODE_ID = re.compile(r"^\S+::\S+")
SAFE_TEST_PATH = re.compile(r"^[\w./:\[\]-]*$")


## Host working copies


def export_commit(repo_cache: str, commit: str, dest: Path) -> Path:
    """Extract the tree of `commit` (no history) into `dest`."""
    dest.mkdir(parents=True, exist_ok=True)
    run(["sh", "-c", f"git -C {shlex.quote(repo_cache)} archive --format=tar {commit} | tar -x -C {shlex.quote(str(dest))}"])
    return dest


def fresh_copy(s0_src: str, dest: Path) -> Path:
    """A git working copy of S₀ at `dest`: one snapshot commit, like the image's /app."""
    if dest.exists():
        shutil.rmtree(dest)
    shutil.copytree(s0_src, dest)
    for cmd in (["git", "init", "--quiet"], ["git", "add", "-A"],
                ["git", "-c", "user.name=forge", "-c", "user.email=forge@local", "commit", "--quiet", "-m", "base"]):
        run(cmd, cwd=dest)
    return dest


def src_patch(workdir: Path, src_dirs: list[str]) -> str:
    """The working copy's changes under the source folders, as the Harbor collect hook takes them."""
    run(["git", "add", "-A"], cwd=workdir)
    paths = [*src_dirs, ":(exclude)*.pyc", ":(exclude)**/__pycache__/**"]
    return run(["git", "diff", "--cached", "--binary", "HEAD", "--", *paths], cwd=workdir).stdout


def apply_patch(workdir: Path, patch: str) -> None:
    if patch.strip():
        subprocess.run(["git", "apply", "--whitespace=nowarn", "-"], cwd=workdir, input=patch,
                       text=True, check=True, capture_output=True)


def make_version(s0_src: str, patch: str, dest: Path) -> Path:
    """S₀ + `patch` as a working copy (S₁ when `patch` is feature.patch)."""
    fresh_copy(s0_src, dest)
    apply_patch(dest, patch)
    return dest


## Running things in containers


def docker_run(image: str, command: str, mounts: dict[str, str] | None = None,
               timeout: int = 900, env: dict[str, str] | None = None) -> subprocess.CompletedProcess:
    """`command` in a throwaway, offline container of `image`; `mounts` maps host path -> container path."""
    cmd = ["docker", "run", "--rm", "--network", "none", "-e", "PYTHONDONTWRITEBYTECODE=1"]
    for key, value in (env or {}).items():
        cmd += ["-e", f"{key}={value}"]
    for host, container in (mounts or {}).items():
        cmd += ["-v", f"{Path(host).resolve()}:{container}"]
    return run(cmd + [image, "sh", "-c", command], timeout=timeout, check=False)


def run_tests(image: str, target: Target, workdir: Path | None = None, path: str = "") -> subprocess.CompletedProcess:
    """The repo's tests (all, or one file / node id) on S₀, or on `workdir` when given."""
    mounts = {str(workdir): "/app"} if workdir else None
    command = f"{target.environment.test_command} {shlex.quote(path) if path else target.test_dir}"
    return docker_run(image, command, mounts)


def failed_tests(output: str) -> list[str]:
    return [line.split()[1] for line in output.splitlines() if line.startswith(("FAILED ", "ERROR "))]


def s0_passing_tests(image: str, target: Target, out_dir: Path) -> tuple[subprocess.CompletedProcess, list[str]]:
    """Run the suite on S₀ and return the node ids that pass (the pass_to_pass baseline)."""
    out_dir.mkdir(parents=True, exist_ok=True)
    command = f"{target.environment.test_command} -p outcomes_plugin {target.test_dir}"
    result = docker_run(image, command, {str(TEMPLATES): "/forge", str(out_dir): "/out"},
                        env={"PYTHONPATH": "/forge", "OUTCOMES_JSON": "/out/s0_outcomes.json"})
    outcomes = json.loads((out_dir / "s0_outcomes.json").read_text())
    return result, sorted(t for t, o in outcomes.items() if o == "passed")


def scratch_dir() -> tempfile.TemporaryDirectory:
    """A temporary folder under runs/, not /tmp: when the pipeline itself runs in a container,
    the host's Docker can mount only paths it shares with the host (the project folder)."""
    SCRATCH_DIR.mkdir(parents=True, exist_ok=True)
    return tempfile.TemporaryDirectory(dir=SCRATCH_DIR)


def collect_tests(image: str, target: Target, workdir: Path, test_file: str) -> tuple[list[str], str]:
    """Node ids in `test_file` (relative to the repo), collected on `workdir`."""
    command = f"{target.environment.test_command} --collect-only {shlex.quote(test_file)}"
    result = docker_run(image, command, {str(workdir): "/app"})
    ids = [line.strip() for line in result.stdout.splitlines() if NODE_ID.match(line.strip())]
    return ids, result.stdout[-3000:] + result.stderr[-2000:]


def run_probe(image: str, code: str, workdir: Path | None = None) -> dict:
    """Run a fact's check script; its last stdout line is a JSON object of observations."""
    with scratch_dir() as tmp:
        (Path(tmp) / "probe.py").write_text(code)
        mounts = {tmp: "/probe"}
        if workdir:
            mounts[str(workdir)] = "/app"
        result = docker_run(image, "cd /app && python /probe/probe.py", mounts, timeout=120)
    lines = [line for line in result.stdout.strip().splitlines() if line.strip()]
    try:
        observed = json.loads(lines[-1])
        if isinstance(observed, dict):
            return observed
    except (IndexError, json.JSONDecodeError):
        pass
    error = (result.stderr.strip().splitlines() or ["no output"])[-1]
    return {"__crash__": error[:200]}


## Grading: the task's own tests/test.sh, as Harbor's verifier runs it


@dataclass
class Grade:
    reward: float
    outcomes: dict[str, str] = field(default_factory=dict)
    f2p_failed: list[str] = field(default_factory=list)
    p2p_broken: list[str] = field(default_factory=list)
    error: str = ""
    log: str = ""


def grade(image: str, tests_dir: Path, patch: str | None) -> Grade:
    """Grade S₀ + `patch` with the task's tests: same script, same rule as the Harbor verifier."""
    with scratch_dir() as tmp:
        artifacts, verifier = Path(tmp) / "artifacts", Path(tmp) / "verifier"
        artifacts.mkdir()
        verifier.mkdir()
        if patch:
            (artifacts / "agent.patch").write_text(patch)
        docker_run(image, "bash /tests/test.sh",
                   {str(tests_dir): "/tests:ro", str(artifacts): "/logs/artifacts", str(verifier): "/logs/verifier"})

        read = lambda name: (verifier / name).read_text() if (verifier / name).exists() else ""
        reward = float(read("reward.txt").strip() or 0)
        outcomes = json.loads(read("outcomes.json") or "{}")
        f2p = json.loads((tests_dir / "fail_to_pass.json").read_text())
        p2p = json.loads((tests_dir / "pass_to_pass.json").read_text())
        return Grade(
            reward=reward,
            outcomes=outcomes,
            f2p_failed=[t for t in f2p if outcomes.get(t) != "passed"],
            p2p_broken=[t for t in p2p if outcomes.get(t) != "passed"],
            error=read("error.txt").strip(),
            log=read("pytest.log"),
        )


def failure_excerpt(log: str, limit: int = 6000) -> str:
    """The failures section of a pytest log, trimmed."""
    start = log.find("= FAILURES =")
    if start < 0:
        start = log.find("= ERRORS =")
    return (log[start:] if start >= 0 else log)[-limit:]
