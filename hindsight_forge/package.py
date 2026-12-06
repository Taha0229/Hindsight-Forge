"""The Harbor task package: files in the layout the hackathon guide specifies, and Harbor runs."""

import json
import shutil
import sys
from pathlib import Path

from hindsight_forge.states import ForgeState
from hindsight_forge.utils import run
from hindsight_forge.workspace import TEMPLATES

# The project's pinned Harbor (0.25.x), next to this interpreter; else whatever is on PATH.
HARBOR = Path(sys.executable).parent / "harbor" if (Path(sys.executable).parent / "harbor").exists() else Path("harbor")


def test_file_name(slug: str) -> str:
    return f"test_feature_{slug.replace('-', '_')}.py"


def write_task_toml(task_dir: Path, state: ForgeState, slug: str, title: str, difficulty: str) -> None:
    target, q = state.target, json.dumps
    collect = (f"mkdir -p /logs/artifacts && cd /app && git add -A && git diff --cached --binary HEAD -- "
               f"{' '.join(target.src_dirs)} > /logs/artifacts/agent.patch")
    (task_dir / "task.toml").write_text(f"""schema_version = "1.4"
artifacts = ["/logs/artifacts"]

[task]
name = {q(f"hindsight-forge/{target.name}-{slug}")}
version = "1.0.0"
description = {q(title)}
authors = []
keywords = [{q(target.name)}, "feature"]

[metadata]
repo = {q(target.repo_url.removesuffix(".git"))}
base_commit = {q(state.base_commit)}
base_ref = {q(state.base_ref)}
license = {q(target.license)}
task_type = "new_feature"
difficulty = {q(difficulty)}
generator = "hindsight-forge"

[verifier]
timeout_sec = 600.0
# Grading runs in a fresh container: only the agent's source diff (collected below) is applied.
environment_mode = "separate"

[[verifier.collect]]
command = {q(collect)}

[agent]
timeout_sec = 1800.0

[environment]
build_timeout_sec = 900.0
""")


def write_static(task_dir: Path, state: ForgeState, instruction: str, patch: str) -> None:
    """Instruction, environment and solution: fixed once the instruction is written."""
    (task_dir / "environment").mkdir(parents=True, exist_ok=True)
    (task_dir / "solution").mkdir(parents=True, exist_ok=True)
    (task_dir / "tests").mkdir(parents=True, exist_ok=True)
    (task_dir / "instruction.md").write_text(instruction)
    shutil.copy(Path(state.run_dir) / "environment" / "Dockerfile", task_dir / "environment" / "Dockerfile")
    (task_dir / "solution" / "feature.patch").write_text(patch)
    shutil.copy(TEMPLATES / "solve.sh", task_dir / "solution" / "solve.sh")
    target = state.target
    test_sh = ((TEMPLATES / "test.sh").read_text()
               .replace("@TEST_DIR@", target.test_dir)
               .replace("@TEST_COMMAND@", target.environment.test_command))
    (task_dir / "tests" / "test.sh").write_text(test_sh)
    for name in ("grade.py", "outcomes_plugin.py"):
        shutil.copy(TEMPLATES / name, task_dir / "tests" / name)
    for script in (task_dir / "solution" / "solve.sh", task_dir / "tests" / "test.sh"):
        script.chmod(0o755)


def write_tests(task_dir: Path, slug: str, code: str, f2p: list[str], p2p_path: str) -> None:
    tests = task_dir / "tests"
    for old in tests.glob("test_feature_*.py"):
        old.unlink()
    (tests / test_file_name(slug)).write_text(code)
    (tests / "fail_to_pass.json").write_text(json.dumps(f2p, indent=0) + "\n")
    shutil.copy(p2p_path, tests / "pass_to_pass.json")


def harbor_run(task_dir: Path, agent: str, jobs_dir: Path) -> float | None:
    """`harbor run` with a built-in agent (oracle, nop); returns the mean reward, None on error."""
    job_name = f"{task_dir.name}-{agent}"
    run([str(HARBOR), "run", "-p", str(task_dir), "-a", agent, "-k", "1", "-o", str(jobs_dir),
         "--job-name", job_name, "-q", "-y"], timeout=1800, check=False)
    result = jobs_dir / job_name / "result.json"
    if not result.exists():
        return None
    evals = json.loads(result.read_text())["stats"]["evals"]
    for stats in evals.values():
        metrics = stats.get("metrics") or []
        if metrics:
            return float(metrics[0]["mean"])
    return None
