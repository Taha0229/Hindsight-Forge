"""`hindsight-forge measure`: blind solvers attempt accepted tasks again, and the results join their evidence.

This measures a library of tasks against a model (the target): its average reward per task, how much its
attempts differ, and the share of tasks it can still learn from. With the default target, the model that
built each task, the average is the self-solve score.
"""

import json
import re
from datetime import datetime
from pathlib import Path

from hindsight_forge.config import (
    DEFAULT_MODEL,
    RUNS_DIR,
    SOLVER_AGENT,
    SOLVER_RUNS,
    TARGET_MODEL,
    load_target,
    resolve_model,
    step_models,
)
from hindsight_forge.difficulty import summarize, target_summary
from hindsight_forge.engine import (
    CACHE_DIR,
    EVIDENCE_DIR,
    TASKS_DIR,
    ForgeEngine,
    _cut_off,
    _never_ran,
    solver_reward,
)
from hindsight_forge.environment import build_image, image_tag
from hindsight_forge.logging_utils import get_logger
from hindsight_forge.states import Attempt, ForgeState
from hindsight_forge.utils import run
from hindsight_forge.workspace import grade

logger = get_logger(__name__)


def _ensure_image(task_dir: Path, tag: str) -> None:
    if run(["docker", "image", "inspect", tag], check=False).returncode != 0:
        build_image(task_dir / "environment", tag)


def measure(target_name: str, names: list[str], solver_models: list[str] | None = None, solver_runs: int | None = None,
            solver_agent: str | None = None, target_model: str | None = None) -> int:
    """Each task's target model (default: the model that built it) attempts it `solver_runs` times, blind."""
    target, engine = load_target(target_name), ForgeEngine()
    run_id = f"measure-{target_name}-{datetime.now():%Y%m%d-%H%M%S}"
    run_dir = RUNS_DIR / run_id
    run_dir.mkdir(parents=True, exist_ok=True)
    agent, runs = solver_agent or SOLVER_AGENT, solver_runs or SOLVER_RUNS
    rows = []
    for name in names:
        evidence_file = EVIDENCE_DIR / f"{name}.json"
        evidence, task_dir = json.loads(evidence_file.read_text()), TASKS_DIR / name
        explorer = (evidence.get("models") or {}).get("explorer") or evidence.get("model", DEFAULT_MODEL)
        goal = resolve_model(target_model) if target_model else TARGET_MODEL or explorer
        models = list(dict.fromkeys([*(resolve_model(m) for m in solver_models or []), goal]))
        tag = image_tag(target, evidence["base_commit"])
        _ensure_image(task_dir, tag)
        state = ForgeState(target_name=target_name, run_id=run_id, run_dir=str(run_dir), target=target, base_image=tag,
                           base_commit=evidence["base_commit"], models=step_models(), solver_models=models,
                           solver_runs=runs, solver_agent=agent, target_model=goal,
                           s0_src=str(CACHE_DIR / "src" / f"{target.name}-{evidence['base_commit'][:12]}"))
        if agent == "deep" and not Path(state.s0_src).exists():
            raise RuntimeError(f"{state.s0_src} is missing: run the pipeline once on this commit first")
        attempt = Attempt(number=0, dir=str(run_dir / name), task_dir=str(task_dir),
                          instruction=(task_dir / "instruction.md").read_text())
        logger.info(f"measure {name}: {models} x{runs} ({agent})")
        results = engine.run_solvers(state, attempt)
        if all(_never_ran(r) or (_cut_off(r) and not r["patch"].strip()) for r in results):  # try once more
            logger.warning(f"measure {name}: no attempt started; running them again")
            results = engine.run_solvers(state, attempt)
        for r in results:
            r["reward"] = None if _never_ran(r) else solver_reward(r, grade(tag, task_dir / "tests", r["patch"]).reward)
        (run_dir / name / "runs.json").write_text(json.dumps(results, indent=1))
        record = {
            "run_id": run_id, "agent": agent, "target_model": goal,
            "target": target_summary(results, goal, explorer),
            "by_model": {m: summarize([r["reward"] for r in results if r["model"] == m and r["reward"] is not None])
                         for m in models},
            "runs": [{k: r.get(k) for k in ("model", "reward", "harbor_reward", "error", "trial", "ran")} for r in results],
        }
        evidence.setdefault("measurements", []).append(record)
        evidence_file.write_text(json.dumps(evidence, indent=1) + "\n")
        if record["target"].get("self"):  # the builder's own score labels the task, as at acceptance
            toml = task_dir / "task.toml"
            toml.write_text(re.sub(r'^difficulty = ".*"$', f'difficulty = "{record["target"]["label"]}"',
                                   toml.read_text(), count=1, flags=re.MULTILINE))
        rows.append((name, record["target"]))
        logger.info(f"measure {name}: {record['target']}")

    print(f"\n{run_id}: {agent}, {runs} attempt(s) per model")
    for name, goal in rows:
        print(f"  {name:45s} {goal.get('model', '–'):18s} mean {goal.get('mean', '–')!s:6s} rewards "
              f"{goal.get('rewards', [])} {goal.get('label', 'never ran')}{'  learnable' if goal.get('learnable') else ''}")
    measured = [g for _, g in rows if g]
    if measured:
        average = sum(g["mean"] for g in measured) / len(measured)
        learnable = sum(g["learnable"] for g in measured)
        print(f"  average reward {average:.3f} over {len(measured)} task(s); learnable {learnable}/{len(measured)}; "
              f"labels {[g['label'] for g in measured]}")
    return 0
