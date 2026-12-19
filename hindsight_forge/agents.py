"""Coding agents (explorer, red team, solver): deep agents on a host working copy.

Files are read and edited through the deep agent's filesystem tools, rooted at the
working copy and limited to the writable paths. Code runs only through `run_tests`,
in an offline container of the base image with the working copy mounted.
"""

import shlex
from pathlib import Path

from deepagents import create_deep_agent
from deepagents.backends import FilesystemBackend
from deepagents.middleware.filesystem import FilesystemPermission
from langchain.agents.middleware import ToolCallLimitMiddleware
from langchain_core.tools import BaseTool, tool
from langgraph.graph.state import CompiledStateGraph

from hindsight_forge.config import DEFAULT_MODEL
from hindsight_forge.languages import language_of
from hindsight_forge.llm import get_model
from hindsight_forge.scope import measure, report
from hindsight_forge.states import Target
from hindsight_forge.workspace import SAFE_TEST_PATH, run_tests, src_patch


def make_run_tests_tool(image: str, target: Target, workdir: Path) -> BaseTool:
    @tool
    def run_tests_tool(path: str = "") -> str:
        """Run the repository's tests. `path`: a test file or node id relative to the repository root
        (e.g. tests/test_basic.py); empty runs the whole suite. Returns the end of the output."""
        if not SAFE_TEST_PATH.match(path):
            return f"Invalid path {shlex.quote(path)}"
        result = run_tests(image, target, workdir, path)
        output = (result.stdout + result.stderr).strip()
        return f"exit code {result.returncode}\n{output[-6000:]}"

    run_tests_tool.name = "run_tests"
    language = language_of(target)
    if language.name != "python":
        run_tests_tool.description = (
            f"Run the repository's tests. `path`: a test file relative to the repository root (e.g. "
            f"{target.test_dir}/{language.test_glob}); empty runs the whole suite. Returns the end of the output.")
    return run_tests_tool


def make_scope_tool(s0_src: Path, workdir: Path, target: Target, min_files: int, min_lines: int,
                    depth: int) -> BaseTool:
    """The explorer measures its own change against the required breadth and depth, as the pipeline will."""

    @tool
    def measure_scope() -> str:
        """Measure your change so far, as the pipeline will: source files and lines of code changed, the
        code layers it reaches, and what is still missing against the required size and depth."""
        patch = src_patch(workdir, target)
        if not patch.strip():
            return "No change under the source folders yet."
        return report(measure(s0_src, workdir, patch, target), min_files, min_lines, depth)

    return measure_scope


def create_coding_agent(
    name: str,
    system_prompt: str,
    image: str,
    target: Target,
    workdir: Path,
    writable: list[str],
    tool_limit: int,
    model: str = DEFAULT_MODEL,
    extra_tools: list[BaseTool] | None = None,
) -> CompiledStateGraph:
    return create_deep_agent(
        model=get_model(model),
        tools=[make_run_tests_tool(image, target, workdir), *(extra_tools or [])],
        system_prompt=system_prompt,
        backend=FilesystemBackend(root_dir=str(workdir), virtual_mode=True),
        permissions=[
            FilesystemPermission(operations=["write"], paths=writable, mode="allow"),
            FilesystemPermission(operations=["write"], paths=["/**"], mode="deny"),
        ],
        middleware=[ToolCallLimitMiddleware(run_limit=tool_limit, exit_behavior="end")],
        name=name,
    )


def final_text(result: dict) -> str:
    """The agent's last message text."""
    for message in reversed(result["messages"]):
        if message.type == "ai" and message.text.strip():
            return message.text.strip()
    return ""
