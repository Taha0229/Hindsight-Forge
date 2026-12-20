"""Paths, settings and environment for Hindsight Forge."""

import os
import tomllib
from pathlib import Path

from dotenv import load_dotenv

from hindsight_forge.logging_utils import configure_logging, get_logger
from hindsight_forge.states import Target

BASE_DIR = Path(__file__).resolve().parent.parent

load_dotenv(BASE_DIR / ".env")
configure_logging()
logger = get_logger(__name__)

# Every run writes its working copies, logs and task packages here.
RUNS_DIR = Path(os.getenv("HF_RUNS_DIR", BASE_DIR / "runs"))
REPO_CACHE_DIR = RUNS_DIR / "cache" / "repos"
TARGETS_DIR = BASE_DIR / "targets"

# The hackathon guide requires Harbor 0.25.x (pinned in pyproject.toml).
HARBOR_VERSION_PREFIX = "0.25."

# Where Claude runs, for the pipeline's steps and for the Claude Code solvers (HF_LLM_PROVIDER):
# - anthropic: the Anthropic API with ANTHROPIC_API_KEY; locally the solvers use the Claude
#   subscription when CLAUDE_CODE_OAUTH_TOKEN is set (HF_SOLVER_AUTH=api to use the key).
# - vertex: Claude on Google Cloud Vertex AI with the application-default credentials
#   (`gcloud auth application-default login`). HF_VERTEX_PROJECT defaults to the credentials'
#   project, HF_VERTEX_LOCATION to `global`. The solvers reach Vertex through a local proxy that
#   adds the credentials, so they never enter the task containers (vertex_proxy.py).
LLM_PROVIDERS = ("anthropic", "vertex")
LLM_PROVIDER = os.getenv("HF_LLM_PROVIDER", "anthropic").strip().lower()
if LLM_PROVIDER not in LLM_PROVIDERS:
    raise ValueError(f"HF_LLM_PROVIDER must be one of {', '.join(LLM_PROVIDERS)}, not {LLM_PROVIDER!r}")
VERTEX_PROJECT = os.getenv("HF_VERTEX_PROJECT", "")
VERTEX_LOCATION = os.getenv("HF_VERTEX_LOCATION", "global")
# Where the task containers find the proxy: the host's address on Docker's default bridge.
VERTEX_PROXY_HOST = os.getenv("HF_VERTEX_PROXY_HOST", "172.17.0.1")

HAIKU = "claude-haiku-5-5"
SONNET = "claude-sonnet-5-5"
OPUS = "claude-opus-5-5"
MODEL_ALIASES = {"haiku": HAIKU, "sonnet": SONNET, "opus": OPUS}

# The pipeline's steps that call a model, each with its own model. Every step uses
# DEFAULT_MODEL unless HF_STEP_MODELS or `--model STEP=MODEL` names another; `all=MODEL`
# sets every step first. A model is a full id or an alias: haiku, sonnet, opus.
MODEL_STEPS = {
    "map": "step 3: one summary per source file, and the test profile",
    "explorer": "step 4: builds the feature (the golden solution)",
    "spec": "steps 7 and 9: the goal spec, and its revision when a fact fails",
    "diversity": "step 8: is the new spec a duplicate of an accepted task",
    "instruction": "step 10: writes instruction.md",
    "tests": "step 11: writes the tests, and rewrites them when a check sends them back",
    "trace": "step 11: quotes the instruction sentence behind each test, and picks the fix for the rest",
    "upstream": "step 14: reads upstream main's commits and changelog",
    "mutants": "step 15: writes slightly wrong versions of the solution",
    "equivalence": "step 15: is a surviving mutant really wrong",
    "red_team": "step 16: tries to score 1.0 without building the feature",
    "hack_judge": "step 16: is a full-score red-team patch genuine",
    "fairness": "step 17: did a solver fail an unfair test",
}
DEFAULT_MODEL = os.getenv("HF_DEFAULT_MODEL", SONNET)


def resolve_model(name: str) -> str:
    return MODEL_ALIASES.get(name.strip().lower(), name.strip())


def parse_step_models(items: list[str] | str) -> dict[str, str]:
    """`["explorer=haiku", "tests=claude-opus-5-5"]` (or the same, comma-separated) → {step: model id}."""
    if isinstance(items, str):
        items = items.split(",")
    models = {}
    for item in filter(None, (i.strip() for i in items)):
        step, sep, model = (part.strip() for part in item.partition("="))
        if not sep or not model:
            raise ValueError(f"expected STEP=MODEL, got {item!r}")
        if step != "all" and step not in MODEL_STEPS:
            raise ValueError(f"unknown step {step!r}; steps: all, {', '.join(MODEL_STEPS)}")
        models[step] = resolve_model(model)
    return models


def step_models(overrides: dict[str, str] | None = None) -> dict[str, str]:
    """The model for every step: DEFAULT_MODEL, then HF_STEP_MODELS, then `overrides`."""
    models = dict.fromkeys(MODEL_STEPS, DEFAULT_MODEL)
    for layer in (parse_step_models(os.getenv("HF_STEP_MODELS", "")), overrides or {}):
        if "all" in layer:
            models = dict.fromkeys(MODEL_STEPS, layer["all"])
        models.update({step: model for step, model in layer.items() if step != "all"})
    return models


# Blind solvers of step 17: each model attempts every task SOLVER_RUNS times.
# HF_SOLVER_MODELS (comma-separated) and HF_SOLVER_RUNS, or `--solvers` and `--solver-runs`.
SOLVER_MODELS = tuple(resolve_model(m) for m in os.getenv("HF_SOLVER_MODELS", f"{SONNET},{HAIKU}").split(",")
                      if m.strip())
SOLVER_RUNS = int(os.getenv("HF_SOLVER_RUNS", "2"))
# How ambitious the explorer is: standard (20-100 lines, one or two files) or hard (80-250 lines,
# two to four files, interacting with existing behaviour). HF_EXPLORER_AMBITION or --ambition.
AMBITIONS = ("standard", "hard")
EXPLORER_AMBITION = os.getenv("HF_EXPLORER_AMBITION", "hard")
# A task the target model solves every time goes back to the explorer this many times, to build on it
# (one task from the real commit). HF_ESCALATIONS or --escalate.
ESCALATIONS = int(os.getenv("HF_ESCALATIONS", "1"))
# How much code a feature must span: a level, or exact numbers "files=N,lines=M". Level 3 is the
# target's own largest feature ([scope] max_files and max_lines). HF_BREADTH or --breadth.
BREADTH_LEVELS = {0: (0, 0), 1: (2, 60), 2: (3, 100)}  # level -> (source files, lines changed)
BREADTH = os.getenv("HF_BREADTH", "0")
# How far down the target's code layers a feature must go: 0 anywhere, 1 below the public interface,
# 2 into the core, 3 from the public interface down to the core. HF_DEPTH or --depth.
DEPTH_LEVELS = (0, 1, 2, 3)
DEPTH = int(os.getenv("HF_DEPTH", "0"))

# How the solvers work: Claude Code through Harbor (claude-code), or the pipeline's own deep agent
# with a 40-call budget (deep). HF_SOLVER_AGENT or --solver-agent.
SOLVER_AGENTS = ("claude-code", "deep")
SOLVER_AGENT = os.getenv("HF_SOLVER_AGENT", "claude-code")
# The model whose difficulty is measured; empty: the explorer's model, so the score is the
# self-solve score. HF_TARGET_MODEL or --target-model. It is always among the solvers.
TARGET_MODEL = resolve_model(os.getenv("HF_TARGET_MODEL", "")) if os.getenv("HF_TARGET_MODEL") else ""

LANGSMITH_DEFAULT_PROJECT = "hindsight-forge-local"


def init_langsmith() -> bool:
    """Trace to LangSmith when a key is set; otherwise turn tracing off so calls don't warn.

    Returns whether tracing is on.
    """
    if not os.getenv("LANGSMITH_API_KEY"):
        os.environ["LANGSMITH_TRACING"] = "false"
        logger.warning("LANGSMITH_API_KEY is not set; LangSmith tracing is off")
        return False

    os.environ.setdefault("LANGSMITH_PROJECT", LANGSMITH_DEFAULT_PROJECT)
    tracing = os.getenv("LANGSMITH_TRACING", "").lower() == "true"
    logger.info(
        f"LangSmith tracing {'on' if tracing else 'off'}, project {os.environ['LANGSMITH_PROJECT']}"
    )
    return tracing


def load_target(name: str) -> Target:
    path = TARGETS_DIR / f"{name}.toml"
    if not path.exists():
        raise FileNotFoundError(f"No target config at {path}")
    return Target.model_validate(tomllib.loads(path.read_text()))
