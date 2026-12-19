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
from hindsight_forge.languages import language_of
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


def src_patch(workdir: Path, target: Target) -> str:
    """The working copy's changes under the source folders, as the Harbor collect hook takes them."""
    run(["git", "add", "-A"], cwd=workdir)
    paths = [*target.src_dirs, *language_of(target).patch_excludes]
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


def working_copy_mounts(target: Target, workdir: Path | None) -> dict[str, str]:
    """A working copy over /app: all of it (Python), or only its source and test folders, so the image's
    installed dependencies inside /app (node_modules) stay visible."""
    if workdir is None:
        return {}
    if language_of(target).mount_repo:
        return {str(workdir): "/app"}
    dirs = [*target.src_dirs, *([] if any(target.test_dir.startswith(f"{d}/") for d in target.src_dirs)
                                 else [target.test_dir])]
    return {str(workdir / d): f"/app/{d}" for d in dirs}


def _suite(target: Target) -> str:
    return target.test_dir if language_of(target).suite_arg == "test_dir" else ""


def run_tests(image: str, target: Target, workdir: Path | None = None, path: str = "") -> subprocess.CompletedProcess:
    """The repo's tests (all, or one file / node id) on S₀, or on `workdir` when given."""
    command = f"{target.environment.test_command} {shlex.quote(path) if path else _suite(target)}"
    return docker_run(image, command, working_copy_mounts(target, workdir) or None)


VITEST_FAIL = re.compile(r"^\s*FAIL\s+(\S.*?)\s*$")
# Errors outside any test, such as vitest's type check of the source ("TypeCheckError: ...").
RUN_ERROR = re.compile(r"^\s*(\w*Error: .+?)\s*$")


def failed_tests(output: str, runner: str = "pytest") -> list[str]:
    if runner == "vitest":
        return list(dict.fromkeys(m.group(1) for line in output.splitlines() if (m := VITEST_FAIL.match(line))))
    return [line.split()[1] for line in output.splitlines() if line.startswith(("FAILED ", "ERROR "))]


def run_errors(output: str) -> list[str]:
    """The error lines of a run that failed with every test passing (vitest's unhandled errors)."""
    return list(dict.fromkeys(m.group(1) for line in output.splitlines() if (m := RUN_ERROR.match(line))))


def _vitest_outcomes(image: str, target: Target, mounts: dict[str, str], path: str, out_dir: Path,
                     name: str) -> tuple[subprocess.CompletedProcess, dict[str, str]]:
    """Run vitest with its JSON report and turn it into {test id: outcome}."""
    command = (f"{target.environment.test_command} {shlex.quote(path) if path else ''} --reporter=default "
               f"--reporter=json --outputFile.json=/out/{name}.json; "
               f"python3 /forge/vitest_outcomes.py /out/{name}.json /out/{name}_outcomes.json /app")
    result = docker_run(image, command, {**mounts, str(TEMPLATES): "/forge", str(out_dir): "/out"})
    outcomes_file = out_dir / f"{name}_outcomes.json"
    return result, json.loads(outcomes_file.read_text()) if outcomes_file.exists() else {}


def s0_passing_tests(image: str, target: Target, out_dir: Path) -> tuple[subprocess.CompletedProcess, list[str]]:
    """Run the suite on S₀ and return the node ids that pass (the pass_to_pass baseline)."""
    out_dir.mkdir(parents=True, exist_ok=True)
    if language_of(target).runner == "vitest":
        result, outcomes = _vitest_outcomes(image, target, {}, "", out_dir, "s0")
        return result, sorted(t for t, o in outcomes.items() if o == "passed")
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
    if language_of(target).runner == "vitest":  # vitest lists a file's tests by running them
        with scratch_dir() as tmp:
            result, outcomes = _vitest_outcomes(image, target, working_copy_mounts(target, workdir), test_file,
                                                Path(tmp), "collect")
        return sorted(outcomes), result.stdout[-3000:] + result.stderr[-2000:]
    command = f"{target.environment.test_command} --collect-only {shlex.quote(test_file)}"
    result = docker_run(image, command, {str(workdir): "/app"})
    ids = [line.strip() for line in result.stdout.splitlines() if NODE_ID.match(line.strip())]
    return ids, result.stdout[-3000:] + result.stderr[-2000:]


def run_probe(image: str, target: Target, code: str, workdir: Path | None = None) -> dict:
    """Run a fact's check script; its last stdout line is a JSON object of observations."""
    language = language_of(target)
    with scratch_dir() as tmp:
        (Path(tmp) / language.probe_name).write_text(code)
        # Inside /app, so the script resolves the repository's own packages and dependencies.
        mounts = {**working_copy_mounts(target, workdir), tmp: "/app/.forge-probe"}
        command = target.environment.probe_command.format(probe=f"/app/.forge-probe/{language.probe_name}")
        result = docker_run(image, f"cd /app && {command}", mounts, timeout=180)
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
            log=read("test.log") or read("pytest.log"),
        )


def failure_excerpt(log: str, limit: int = 6000) -> str:
    """The failures section of a pytest or vitest log, trimmed."""
    start = log.find("= FAILURES =")
    if start < 0:
        start = log.find("= ERRORS =")
    if start < 0:
        start = log.find("Failed Tests")
    return (log[start:] if start >= 0 else log)[-limit:]
