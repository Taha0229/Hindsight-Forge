"""Command line entry point: `uv run hindsight-forge <command>`."""

import argparse
import logging
import os
import shutil
import subprocess
import sys
import time
from datetime import datetime

from langchain_core.tracers.langchain import wait_for_all_tracers
from langgraph.checkpoint.memory import InMemorySaver
from langsmith import traceable
from pydantic import BaseModel

from hindsight_forge.config import BASE_DIR, DEFAULT_MODEL, RUNS_DIR, SOLVER_MODELS, init_langsmith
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
def _check_models() -> bool:
    ok = True
    for model in dict.fromkeys((DEFAULT_MODEL, *SOLVER_MODELS)):
        start = time.time()
        try:
            reply = get_model(model, max_tokens=1024).invoke("Reply with the single word: ok")
            echo = ask(_Echo, "Give the word 'step' and its length.", model=model)
            print(f"  {model:18s} ok   {time.time() - start:4.1f}s  {reply.text.strip()[:10]!r}, structured {echo.model_dump()}")
        except Exception as e:
            ok = False
            print(f"  {model:18s} FAIL {type(e).__name__}: {str(e)[:150]}")
    return ok


def check() -> int:
    """Check the environment: Anthropic API models, LangSmith, Harbor and Docker."""
    print(f"Anthropic API: key {'set' if os.getenv('ANTHROPIC_API_KEY') else 'MISSING (set ANTHROPIC_API_KEY in .env)'}")
    tracing = init_langsmith()
    ok = _check_models()

    if tracing:
        wait_for_all_tracers()
        print(f"LangSmith: trace 'setup-check' sent to project {os.environ['LANGSMITH_PROJECT']}")
    else:
        print("LangSmith: tracing off (set LANGSMITH_API_KEY in .env)")

    print(f"Harbor: {_version([str(HARBOR), '--version'])}")
    print(f"Docker: {_version(['docker', 'version', '--format', '{{.Server.Version}}'])}")
    return 0 if ok else 1


def run(target: str, tasks: int, max_explorations: int, skip: list[str], harden: list[str] | None = None,
        repo: str | None = None, ref: str | None = None, live: bool = False, events: bool = False) -> int:
    """Run the pipeline on a target from targets/."""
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
              "skip": skip, "harden": harden or [], "repo": repo, "ref": ref}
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


def main() -> None:
    parser = argparse.ArgumentParser(prog="hindsight-forge")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("check", help=check.__doc__)
    run_parser = commands.add_parser("run", help=run.__doc__)
    run_parser.add_argument("--target", default="click", help="name of a file in targets/")
    run_parser.add_argument("--tasks", type=int, default=5, help="accepted tasks to produce")
    run_parser.add_argument("--max-explorations", type=int, default=12)
    run_parser.add_argument("--skip", nargs="*", default=[], choices=["mutation", "red_team", "solver"],
                            help="optional checks to skip")
    run_parser.add_argument("--repo", help="local clone (or URL) to read the target from; default: the target's repo_url")
    run_parser.add_argument("--ref", help="release tag or 40-character commit; default: the target's ref")
    run_parser.add_argument("--live", action="store_true", help="show the run as a live dashboard")
    run_parser.add_argument("--events", action="store_true", help="print the run as JSON lines on stdout (web UI)")

    harden_parser = commands.add_parser("harden", help="send accepted tasks through the red team again")
    harden_parser.add_argument("--target", default="click")
    harden_parser.add_argument("tasks", nargs="*", help="task names under tasks/ (default: all of the target's)")
    harden_parser.add_argument("--live", action="store_true", help="show the run as a live dashboard")

    dashboard_parser = commands.add_parser("dashboard", help="accepted tasks and how each was validated")
    dashboard_parser.add_argument("task", nargs="?", help="a task name for its details (default: the overview)")

    args = parser.parse_args()
    if args.command == "check":
        sys.exit(check())
    if args.command == "run":
        sys.exit(run(args.target, args.tasks, args.max_explorations, args.skip, repo=args.repo, ref=args.ref,
                     live=args.live, events=args.events))
    if args.command == "harden":
        names = args.tasks or sorted(p.stem for p in (BASE_DIR / "evidence").glob(f"{args.target}-*.json"))
        sys.exit(run(args.target, 0, 0, [], harden=names, live=args.live))
    if args.command == "dashboard":
        sys.exit(dashboard(args.task))


if __name__ == "__main__":
    main()
