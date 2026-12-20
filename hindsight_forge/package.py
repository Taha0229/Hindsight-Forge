"""The Harbor task package: files in the layout the hackathon guide specifies, and Harbor runs."""

import json
import os
import shutil
import sys
import tomllib
from pathlib import Path

from hindsight_forge.config import LLM_PROVIDER
from hindsight_forge.languages import PYTHON, Language, language_of
from hindsight_forge.states import ForgeState
from hindsight_forge.utils import run
from hindsight_forge.vertex_proxy import vertex_proxy, without_anthropic_credentials
from hindsight_forge.workspace import TEMPLATES

# The project's pinned Harbor (0.25.x), next to this interpreter; else whatever is on PATH.
HARBOR = Path(sys.executable).parent / "harbor" if (Path(sys.executable).parent / "harbor").exists() else Path("harbor")


def test_file_name(slug: str, language: Language = PYTHON) -> str:
    return language.test_file_name(slug)


def write_task_toml(task_dir: Path, state: ForgeState, slug: str, title: str, difficulty: str,
                    agent_timeout: float = 1800.0) -> None:
    """task.toml; `agent_timeout`: seconds a solver gets (more for a larger solution, see scope.agent_timeout)."""
    target, q, language = state.target, json.dumps, language_of(state.target)
    # Python tasks keep the original hook; other languages also drop test files inside the source folders.
    excludes = "" if language.name == "python" else " " + " ".join(f"'{e}'" for e in language.patch_excludes)
    collect = (f"mkdir -p /logs/artifacts && cd /app && git add -A && git diff --cached --binary HEAD -- "
               f"{' '.join(target.src_dirs)}{excludes} > /logs/artifacts/agent.patch")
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
timeout_sec = {agent_timeout:.1f}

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
    language = language_of(target)
    test_sh = ((TEMPLATES / language.test_script).read_text()
               .replace("@TEST_DIR@", target.test_dir)
               .replace("@TEST_GLOB@", f"{language.test_prefix}*{language.test_suffix}")
               .replace("@TEST_COMMAND@", target.environment.test_command))
    (task_dir / "tests" / "test.sh").write_text(test_sh)
    for name in language.grader_files:
        shutil.copy(TEMPLATES / name, task_dir / "tests" / name)
    for script in (task_dir / "solution" / "solve.sh", task_dir / "tests" / "test.sh"):
        script.chmod(0o755)


def write_tests(task_dir: Path, slug: str, code: str, f2p: list[str], p2p_path: str,
                language: Language = PYTHON) -> None:
    tests = task_dir / "tests"
    for old in tests.glob(f"{language.test_prefix}*{language.test_suffix}"):
        old.unlink()
    (tests / test_file_name(slug, language)).write_text(code)
    (tests / "fail_to_pass.json").write_text(json.dumps(f2p, indent=0) + "\n")
    shutil.copy(p2p_path, tests / "pass_to_pass.json")


# Appended to the Dockerfile of a private copy of the task, for blind-solver runs only (the task package
# is unchanged). Harbor skips its own install when `claude` is already there; its install fetches Node.js
# from apt in every container, which with several trials at once took 15 minutes.
SOLVER_LAYER = """
# Blind-solver runs only: Claude Code, installed once into a cached layer.
RUN apt-get update && apt-get install -y --no-install-recommends curl procps && rm -rf /var/lib/apt/lists/* \\
 && curl -fsSL https://downloads.claude.ai/claude-code-releases/bootstrap.sh | bash \\
 && /root/.local/bin/claude --version
"""


def solver_copy(task_dir: Path, dest: Path) -> Path:
    """The task with Claude Code preinstalled in its image: same instruction, repository and tests."""
    if dest.exists():
        shutil.rmtree(dest)
    shutil.copytree(task_dir, dest)
    dockerfile = dest / "environment" / "Dockerfile"
    dockerfile.write_text(dockerfile.read_text().rstrip() + "\n" + SOLVER_LAYER)
    return dest


def harbor_solve(task_dir: Path, models: list[str], runs: int, jobs_dir: Path, job_name: str) -> list[dict]:
    """Claude Code attempts the task through Harbor, as a solver would: `runs` trials per model, at once.

    It sees only the instruction and the repository; web search and fetch are off. With
    HF_LLM_PROVIDER=vertex it runs on Vertex AI through a local proxy (vertex_proxy.py), and no
    Anthropic credential enters the container. Otherwise it runs locally on the Claude subscription
    when CLAUDE_CODE_OAUTH_TOKEN is set (HF_SOLVER_AUTH=api to use the key), else on ANTHROPIC_API_KEY.
    One record per trial: the model, the source patch it left (collected by the task's own hook) and
    Harbor's reward.
    """
    model_args = [arg for model in models for arg in ("-m", f"anthropic/{model}")]
    task = solver_copy(task_dir, jobs_dir.parent / "solver_task")
    # The trials run at once; the job gets their time limit, plus setup and grading.
    agent_timeout = tomllib.loads((task_dir / "task.toml").read_text()).get("agent", {}).get("timeout_sec", 1800)
    command = [str(HARBOR), "run", "-p", str(task), "-a", "claude-code", *model_args, "-k", str(runs),
               "-n", str(len(models) * runs), "-o", str(jobs_dir), "--job-name", job_name,
               "--agent-setup-timeout-multiplier", "3",  # in case the preinstalled Claude Code is not found
               "--ak", "disable_web_search=true", "-q", "-y"]
    timeout = max(7200, int(agent_timeout) + 3600)
    if LLM_PROVIDER == "vertex":
        with vertex_proxy() as proxy:
            run(command + proxy.harbor_args(), timeout=timeout, check=False,
                env=without_anthropic_credentials(dict(os.environ)))
    else:
        env = dict(os.environ)
        if env.get("CLAUDE_CODE_OAUTH_TOKEN") and env.get("HF_SOLVER_AUTH", "").lower() != "api":
            env["CLAUDE_FORCE_OAUTH"] = "1"
        run(command, timeout=timeout, check=False, env=env)

    records = []
    for result_file in sorted((jobs_dir / job_name).glob("*/result.json")):
        result, trial = json.loads(result_file.read_text()), result_file.parent
        model = ((result.get("config") or {}).get("agent") or {}).get("model_name") or ""
        patch_file = trial / "artifacts" / "logs" / "artifacts" / "agent.patch"
        exception = result.get("exception_info") or {}
        records.append({
            "model": model.split("/", 1)[-1], "agent": "claude-code", "trial": trial.name,
            "patch": patch_file.read_text() if patch_file.exists() else "",
            "harbor_reward": ((result.get("verifier_result") or {}).get("rewards") or {}).get("reward"),
            "ran": result.get("agent_execution") is not None,  # False: it failed before the agent started
            "error": f"{exception.get('exception_type', '')}: {exception.get('exception_message', '')}"[:300]
            if exception else "",
        })
    return records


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
