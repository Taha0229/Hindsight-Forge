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

# Claude through the Anthropic API (ANTHROPIC_API_KEY)
HAIKU = "claude-haiku-5-5"
SONNET = "claude-sonnet-5-5"
OPUS = "claude-opus-5-5"
# The pipeline's own steps (explorer, spec, tests, judges, red team).
DEFAULT_MODEL = os.getenv("HF_DEFAULT_MODEL", SONNET)
# Blind solvers of step 17: each model attempts every task SOLVER_RUNS times.
SOLVER_MODELS = (SONNET, HAIKU)
SOLVER_RUNS = 2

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
