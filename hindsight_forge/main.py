"""Command line entry point: `uv run hindsight-forge <command>`."""

import argparse
import logging
import os
import re
import shutil
import subprocess
import sys
import time
from datetime import datetime

from langchain_core.tracers.langchain import wait_for_all_tracers
from langgraph.checkpoint.memory import InMemorySaver
from langsmith import traceable
from pydantic import BaseModel

from hindsight_forge.config import (
    AMBITIONS,
    BASE_DIR,
    BREADTH,
    DEPTH,
    DEPTH_LEVELS,
    ESCALATIONS,
    EXPLORER_AMBITION,
    LLM_PROVIDER,
    MODEL_STEPS,
    RUNS_DIR,
    SOLVER_AGENT,
    SOLVER_AGENTS,
    SOLVER_MODELS,
    SOLVER_RUNS,
    TARGET_MODEL,
    VERTEX_LOCATION,
    VERTEX_PROJECT,
    init_langsmith,
    parse_step_models,
    resolve_model,
    step_models,
)
from hindsight_forge.dashboard import EventStream, LiveRun, dashboard
from hindsight_forge.engine import ForgeEngine
from hindsight_forge.llm import ask, get_model
from hindsight_forge.logging_utils import LOG_FORMAT
from hindsight_forge.package import HARBOR


class _Echo(BaseModel):
    word: str
    length: int


def _version(command: list[str]) -> str:
    if not shutil.which(command[0]):
        return "not found"
    result = subprocess.run(command, capture_output=True, text=True, timeout=30)
    return (result.stdout or result.stderr).strip().splitlines()[0] if result.returncode == 0 else "error"


@traceable(name="setup-check")
def _check_models(models: list[str]) -> bool:
    ok = True
    for model in dict.fromkeys(models):
        start = time.time()
        try:
            reply = get_model(model, max_tokens=1024).invoke("Reply with the single word: ok")
            echo = ask(_Echo, "Give the word 'step' and its length.", model=model)
            print(f"  {model:18s} ok   {time.time() - start:4.1f}s  {reply.text.strip()[:10]!r}, structured {echo.model_dump()}")
        except Exception as e:
            ok = False
            print(f"  {model:18s} FAIL {type(e).__name__}: {str(e)[:150]}")
    return ok


def check(models: dict[str, str] | None = None, solver_models: list[str] | None = None,
          solver_runs: int | None = None, solver_agent: str | None = None, target_model: str | None = None) -> int:
    """Check the environment: the models each step would use, LangSmith, Harbor and Docker."""
    if LLM_PROVIDER == "vertex":
        print(f"Vertex AI: project {VERTEX_PROJECT or 'from the application-default credentials'}, "
              f"location {VERTEX_LOCATION}; solvers through the local proxy")
    else:
        print(f"Anthropic API: key {'set' if os.getenv('ANTHROPIC_API_KEY') else 'MISSING (set ANTHROPIC_API_KEY in .env)'}")
    tracing = init_langsmith()
    models, solver_models, solver_runs = _resolve_models(models, solver_models, solver_runs)
    print("Models:")
    for step, model in models.items():
        print(f"  {step:12s} {model:18s} {MODEL_STEPS[step]}")
    target_model = resolve_model(target_model) if target_model else TARGET_MODEL or models["explorer"]
    print(f"  {'solvers':12s} {' + '.join(dict.fromkeys([*solver_models, target_model]))}, {solver_runs} run(s) "
          f"each, as {solver_agent or SOLVER_AGENT}; target {target_model}")
    print("Calling each model:")
    ok = _check_models([*models.values(), *solver_models])

    if tracing:
        wait_for_all_tracers()
        print(f"LangSmith: trace 'setup-check' sent to project {os.environ['LANGSMITH_PROJECT']}")
    else:
        print("LangSmith: tracing off (set LANGSMITH_API_KEY in .env)")

    print(f"Harbor: {_version([str(HARBOR), '--version'])}")
    print(f"Docker: {_version(['docker', 'version', '--format', '{{.Server.Version}}'])}")
    return 0 if ok else 1


def _resolve_models(models: dict[str, str] | None, solver_models: list[str] | None,
                    solver_runs: int | None) -> tuple[dict[str, str], list[str], int]:
    """Each step's model, the solver models and their runs: the CLI's, else the environment's, else the defaults."""
    return (step_models(models), [resolve_model(m) for m in solver_models] if solver_models else list(SOLVER_MODELS),
            solver_runs or SOLVER_RUNS)


def run(target: str, tasks: int, max_explorations: int, skip: list[str], harden: list[str] | None = None,
        repo: str | None = None, ref: str | None = None, live: bool = False, events: bool = False,
        models: dict[str, str] | None = None, solver_models: list[str] | None = None,
        solver_runs: int | None = None, solver_agent: str | None = None, target_model: str | None = None,
        ambition: str | None = None, escalate: int | None = None, harden_from: str = "red_team",
        breadth: str | None = None, depth: int | None = None) -> int:
    """Run the pipeline on a target from targets/."""
    models, solver_models, solver_runs = _resolve_models(models, solver_models, solver_runs)
    run_id = f"{target}-{datetime.now():%Y%m%d-%H%M%S}"
    log_file = RUNS_DIR / run_id / "run.log"  # the run's full log, kept with its other files
    log_file.parent.mkdir(parents=True, exist_ok=True)
    file_handler = logging.FileHandler(log_file)
    file_handler.setFormatter(logging.Formatter(LOG_FORMAT))
    logging.getLogger().addHandler(file_handler)

    graph = ForgeEngine().get_graph(checkpointer=InMemorySaver())
    config = {
        "configurable": {"thread_id": run_id},
        "run_name": f"forge {run_id}",
        "metadata": {"run_id": run_id, "target": target},
        "recursion_limit": 2000,
    }
    inputs = {"target_name": target, "run_id": run_id, "task_count": tasks, "max_explorations": max_explorations,
              "skip": skip, "harden": harden or [], "harden_from": harden_from, "repo": repo, "ref": ref,
              "models": models, "solver_models": solver_models, "solver_runs": solver_runs,
              "solver_agent": solver_agent or "", "target_model": resolve_model(target_model) if target_model else "",
              "ambition": ambition or "", "escalate": -1 if escalate is None else escalate,
              "breadth": breadth or "", "depth": -1 if depth is None else depth}
    try:
        if live or events:
            state = {}
            view_type = LiveRun if live else EventStream
            with view_type(run_id, tasks, max_explorations, harden or []) as view:
                for mode, chunk in graph.stream(inputs, config, stream_mode=["tasks", "values"]):
                    view.on(mode, chunk)
                    if mode == "values":
                        state = chunk
        else:
            state = graph.invoke(inputs, config)
    finally:
        wait_for_all_tracers()
        logging.getLogger().removeHandler(file_handler)

    print(f"run:          {run_id}  ({state['run_dir']})")
    print(f"base_commit:  {state['base_commit']}  ({state['base_ref']}), harbor {state['harbor_version']}")
    print(f"S₀:           {state['base_image']}  ({state['s0_test_summary']})")
    print(f"explorations: {state.get('explorations', 0)}")
    print(f"accepted:     {state.get('accepted', [])}")
    for record in state.get("dropped", []):
        print(f"dropped:      attempt {record['attempt']} {record['slug'] or ''}: {record['reason']}")
    return 0 if len(state.get("accepted", [])) >= max(tasks, len(harden or [])) else 1


def _step_model(item: str) -> dict[str, str]:
    try:
        return parse_step_models([item])
    except ValueError as e:
        raise argparse.ArgumentTypeError(str(e)) from e


def _breadth(value: str) -> str:
    """A breadth level 0-3, or "files=N,lines=M" (either may be left out)."""
    text = value.strip()
    pair = r"(files|lines)=\d+"
    if text in ("0", "1", "2", "3") or re.fullmatch(rf"{pair}(,{pair})?", text):
        return text
    raise argparse.ArgumentTypeError(f'expected a level 0-3 or "files=N,lines=M", got {value!r}')


def _positive(value: str) -> int:
    if not value.isdigit() or int(value) < 1:
        raise argparse.ArgumentTypeError(f"expected a whole number of 1 or more, got {value!r}")
    return int(value)


def _model_options() -> argparse.ArgumentParser:
    """`--model`, `--solvers` and `--solver-runs`, shared by check, run and harden."""
    options = argparse.ArgumentParser(add_help=False)
    options.add_argument("--model", dest="models", action="append", type=_step_model, default=[], metavar="STEP=MODEL",
                         help="the model for one step, repeatable; `all=MODEL` sets every step. Steps: "
                              f"{', '.join(MODEL_STEPS)}. MODEL: a model id or haiku, sonnet, opus")
    options.add_argument("--solvers", nargs="+", metavar="MODEL", help="blind solver models (default: sonnet haiku)")
    options.add_argument("--solver-runs", type=_positive, help="attempts per solver model (default: 2)")
    options.add_argument("--solver-agent", choices=SOLVER_AGENTS,
                         help="claude-code: Claude Code through Harbor; deep: the pipeline's own agent "
                              f"(default: {SOLVER_AGENT})")
    options.add_argument("--target-model", metavar="MODEL",
                         help="the model whose difficulty is measured (default: the explorer's model)")
    return options


def main() -> None:
    parser = argparse.ArgumentParser(prog="hindsight-forge")
    commands = parser.add_subparsers(dest="command", required=True)
    model_options = _model_options()
    commands.add_parser("check", help=check.__doc__, parents=[model_options])
    run_parser = commands.add_parser("run", help=run.__doc__, parents=[model_options])
    run_parser.add_argument("--target", default="click", help="name of a file in targets/")
    run_parser.add_argument("--tasks", type=int, default=5, help="accepted tasks to produce")
    run_parser.add_argument("--max-explorations", type=int, default=12)
    run_parser.add_argument("--skip", nargs="*", default=[], choices=["trace", "mutation", "red_team", "solver"],
                            help="optional checks to skip")
    run_parser.add_argument("--repo", help="local clone (or URL) to read the target from; default: the target's repo_url")
    run_parser.add_argument("--ref", help="release tag or 40-character commit; default: the target's ref")
    run_parser.add_argument("--live", action="store_true", help="show the run as a live dashboard")
    run_parser.add_argument("--events", action="store_true", help="print the run as JSON lines on stdout (web UI)")
    run_parser.add_argument("--ambition", choices=AMBITIONS,
                            help=f"how big a feature the explorer aims for (default: {EXPLORER_AMBITION})")
    run_parser.add_argument("--escalate", type=int, metavar="N",
                            help="times a task the target model always solves goes back to the explorer to build "
                                 f"on (default: {ESCALATIONS}; 0: never)")
    run_parser.add_argument("--breadth", type=_breadth, metavar="LEVEL|files=N,lines=M",
                            help="how much code a feature must change: 0 any, 1 two files and 60 lines, 2 three "
                                 "files and 100 lines, 3 the target's largest ([scope] in its target file), or "
                                 f"exact numbers (default: {BREADTH})")
    run_parser.add_argument("--depth", type=int, choices=DEPTH_LEVELS,
                            help="how far down the target's code layers a feature must go: 0 anywhere, 1 below "
                                 "the public interface, 2 into the core, 3 from the public interface down to the "
                                 f"core (default: {DEPTH})")

    harden_parser = commands.add_parser("harden", help="send accepted tasks through the checks again",
                                        parents=[model_options])
    harden_parser.add_argument("--target", default="click")
    harden_parser.add_argument("tasks", nargs="*", help="task names under tasks/ (default: all of the target's)")
    harden_parser.add_argument("--live", action="store_true", help="show the run as a live dashboard")
    harden_parser.add_argument("--from", dest="harden_from", choices=["red_team", "trace"], default="red_team",
                               help="red_team: a new red-team attempt (default); trace: trace the tests to the "
                                    "instruction again, then every check")

    measure_parser = commands.add_parser("measure", parents=[model_options],
                                         help="blind solvers attempt accepted tasks again; results join their evidence")
    measure_parser.add_argument("--target", default="click")
    measure_parser.add_argument("tasks", nargs="*", help="task names under tasks/ (default: all of the target's)")

    dashboard_parser = commands.add_parser("dashboard", help="accepted tasks and how each was validated")
    dashboard_parser.add_argument("task", nargs="?", help="a task name for its details (default: the overview)")

    args = parser.parse_args()
    if args.command in ("check", "run", "harden", "measure"):
        model_args = {"models": {step: model for item in args.models for step, model in item.items()},
                      "solver_models": args.solvers, "solver_runs": args.solver_runs,
                      "solver_agent": args.solver_agent, "target_model": args.target_model}
    if args.command == "check":
        sys.exit(check(**model_args))
    if args.command == "run":
        sys.exit(run(args.target, args.tasks, args.max_explorations, args.skip, repo=args.repo, ref=args.ref,
                     live=args.live, events=args.events, ambition=args.ambition, escalate=args.escalate,
                     breadth=args.breadth, depth=args.depth, **model_args))
    if args.command == "harden":
        names = args.tasks or sorted(p.stem for p in (BASE_DIR / "evidence").glob(f"{args.target}-*.json"))
        sys.exit(run(args.target, 0, 0, [], harden=names, live=args.live, harden_from=args.harden_from,
                     **model_args))
    if args.command == "measure":
        from hindsight_forge.measure import measure

        names = args.tasks or sorted(p.stem for p in (BASE_DIR / "evidence").glob(f"{args.target}-*.json"))
        model_args.pop("models")
        sys.exit(measure(args.target, names, **model_args))
    if args.command == "dashboard":
        sys.exit(dashboard(args.task))


if __name__ == "__main__":
    main()
