"""Command line entry point: `uv run hindsight-forge <command>`."""

import argparse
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

from hindsight_forge.config import BASE_DIR, DEFAULT_MODEL, SOLVER_MODELS, init_langsmith
from hindsight_forge.engine import ForgeEngine
from hindsight_forge.llm import ask, get_model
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


def run(target: str, tasks: int, max_explorations: int, skip: list[str], harden: list[str] | None = None) -> int:
    """Run the pipeline on a target from targets/."""
    run_id = f"{target}-{datetime.now():%Y%m%d-%H%M%S}"
    graph = ForgeEngine().get_graph(checkpointer=InMemorySaver())
    config = {
        "configurable": {"thread_id": run_id},
        "run_name": f"forge {run_id}",
        "metadata": {"run_id": run_id, "target": target},
        "recursion_limit": 2000,
    }
    inputs = {"target_name": target, "run_id": run_id, "task_count": tasks,
              "max_explorations": max_explorations, "skip": skip, "harden": harden or []}
    try:
        state = graph.invoke(inputs, config)
    finally:
        wait_for_all_tracers()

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

    harden_parser = commands.add_parser("harden", help="send accepted tasks through the red team again")
    harden_parser.add_argument("--target", default="click")
    harden_parser.add_argument("tasks", nargs="*", help="task names under tasks/ (default: all of the target's)")

    args = parser.parse_args()
    if args.command == "check":
        sys.exit(check())
    if args.command == "run":
        sys.exit(run(args.target, args.tasks, args.max_explorations, args.skip))
    if args.command == "harden":
        names = args.tasks or sorted(p.stem for p in (BASE_DIR / "evidence").glob(f"{args.target}-*.json"))
        sys.exit(run(args.target, 0, 0, [], harden=names))


if __name__ == "__main__":
    main()
