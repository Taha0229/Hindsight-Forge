"""The core graph: one run turns a pinned target repository into validated Harbor task packages.

Setup runs once per repo (steps 1-3). Then each exploration produces at most one task
(steps 4-17): a dropped or accepted task starts a new exploration until enough are accepted.
A test fix from any check loops back through the oracle check (step 12).
"""

import functools
import hashlib
import json
import re
import shutil
from fnmatch import fnmatch
from importlib.metadata import version
from pathlib import Path
from typing import Literal

from langchain_core.messages import HumanMessage
from langgraph.graph.state import END, CompiledStateGraph, StateGraph
from langgraph.types import Checkpointer, Command

from hindsight_forge import prompts
from hindsight_forge.agents import create_coding_agent, final_text, make_scope_tool
from hindsight_forge.analysis import analyze, changed_files
from hindsight_forge.config import (
    BASE_DIR,
    BREADTH,
    DEPTH,
    ESCALATIONS,
    EXPLORER_AMBITION,
    HARBOR_VERSION_PREFIX,
    REPO_CACHE_DIR,
    RUNS_DIR,
    SOLVER_AGENT,
    SOLVER_MODELS,
    SOLVER_RUNS,
    TARGET_MODEL,
    init_langsmith,
    load_target,
    step_models,
)
from hindsight_forge.difficulty import target_summary
from hindsight_forge.enums import ForgeNodes as N
from hindsight_forge.environment import build_image, image_tag, render_dockerfile
from hindsight_forge.languages import language_of
from hindsight_forge.llm import ask, ask_text, get_model
from hindsight_forge.logging_utils import get_logger
from hindsight_forge.package import (
    harbor_run,
    harbor_solve,
    test_file_name,
    write_static,
    write_task_toml,
    write_tests,
)
from hindsight_forge.parsers import (
    DiversityVerdict,
    FairnessVerdict,
    GoalSpec,
    MisledVerdict,
    MutantSet,
    QuotedVerdict,
    RevisedFacts,
    TestFile,
    TestTrace,
    UpstreamVerdict,
)
from hindsight_forge.repo import resolve_ref, sync_bare_clone
from hindsight_forge.scope import (
    DEPTH_RULES,
    MIN_FILE_LINES,
    agent_timeout,
    check_depth,
    describe,
    layers_text,
    measure,
    parse_breadth,
    report,
    shortfall,
)
from hindsight_forge.states import Attempt, Fact, ForgeInput, ForgeState
from hindsight_forge.utils import run, update_manifest
from hindsight_forge.workspace import (
    collect_tests,
    export_commit,
    failed_tests,
    failure_excerpt,
    fresh_copy,
    grade,
    make_version,
    run_errors,
    run_probe,
    run_tests,
    s0_passing_tests,
    src_patch,
)

logger = get_logger(__name__)

TASKS_DIR = BASE_DIR / "tasks"  # accepted task packages (the submission)
EVIDENCE_DIR = BASE_DIR / "evidence"  # validation evidence, one file per accepted task
CACHE_DIR = RUNS_DIR / "cache"

MAX_FIX_ROUNDS = {"oracle": 3, "nop": 1, "trace": 2, "instruction": 2, "mutation": 1, "red_team": 1, "solver": 1}
EXPLORER_FIX_ROUNDS = 2
MUTANT_COUNT = 5

def guarded(node):
    """An error inside an exploration drops that exploration instead of the whole run."""

    @functools.wraps(node)
    def wrapper(self, state: ForgeState):
        try:
            return node(self, state)
        except Exception as e:
            logger.exception(f"{node.__name__} failed")
            attempt = state.attempt.model_copy(deep=True) if state.attempt else Attempt(
                number=state.explorations, dir="", task_dir="")
            return self._drop(attempt, f"error in {node.__name__}: {type(e).__name__}: {str(e)[:300]}")

    return wrapper


def _strip_fences(code: str) -> str:
    code = code.strip()
    if code.startswith("```"):
        code = code.split("\n", 1)[1] if "\n" in code else ""
        code = code.rsplit("```", 1)[0]
    return code.strip() + "\n"


def _json(text: str | None) -> dict:
    try:
        value = json.loads(text or "")
        return value if isinstance(value, dict) else {}
    except json.JSONDecodeError:
        return {}


def _normalize(text: str) -> str:
    return " ".join(re.sub(r"[`*]", "", text).split())


def _quoted(quote: str, instruction: str) -> bool:
    """Is the quote in the instruction, verbatim? Markdown marks and spacing aside; `...` may join parts."""
    parts = [p.strip(" .-") for p in re.split(r"\.\.\.|…", _normalize(quote))]
    parts = [p for p in parts if p]
    return bool(parts) and sum(map(len, parts)) >= 12 and all(p in _normalize(instruction) for p in parts)


def judge(prompt: str, sources: dict[str, str], model: str, careful: bool,
          schema: type[QuotedVerdict] = QuotedVerdict) -> dict:
    """A yes/no judge that quotes its sources; every quote is checked against the text it names.

    One retry names the quotes that were not found. If a quote is still not found, or none is given,
    the verdict is recorded as unverified and its answer becomes `careful`, the one that keeps the
    task strict.
    """
    def missing(v: QuotedVerdict) -> list[str]:
        return [f'- {q.source}: "{q.text}"' for q in v.quotes if not _quoted(q.text, sources.get(q.source, ""))]

    verdict = ask(schema, prompt, model=model)
    if missing(verdict) or not verdict.quotes:
        verdict = ask(schema, prompt + prompts.QUOTES_RETRY.format(
            missing="\n".join(missing(verdict)) or "- (no quotes given)"), model=model)
    bad = missing(verdict)
    quotes = [q.model_dump() for q in verdict.quotes if _quoted(q.text, sources.get(q.source, ""))]
    verified = bool(quotes) and not bad
    return {"yes": verdict.yes if verified else careful, "reason": verdict.reason, "quotes": quotes,
            "verified": verified, **({} if verified else {"judged": verdict.yes, "unchecked": bad}),
            **verdict.model_dump(exclude={"yes", "reason", "quotes"})}


def test_summary(output: str) -> str:
    """The runner's count line: pytest's last line, vitest's "Tests  N passed (N)"."""
    lines = output.strip().splitlines()
    return next((line.strip() for line in reversed(lines) if re.search(r"\d+ (passed|failed)", line)),
                lines[-1] if lines else "")


def short(model: str | None) -> str:
    return (model or "?").removeprefix("claude-")


# Harbor errors that are the agent's own result (it ran out of time or context, or refused); any other
# error (a rate or usage limit, an overloaded API, a lost connection) cut the attempt short.
AGENT_LIMITS = {"AgentTimeoutError", "ContextWindowExceededError", "ContextLengthExceededError",
                "OutputLengthExceededError", "OutputTokenExceededError", "AgentSafetyRefusalError",
                "VerifierTimeoutError", "VerifierOutputParseError", "RewardFileNotFoundError", "RewardFileEmptyError"}


def _cut_off(solver_run: dict) -> bool:
    """The trial stopped on an API or infrastructure error, not on the agent's own limits."""
    error = (solver_run.get("error") or "").split(":", 1)[0].strip()
    return bool(error) and error not in AGENT_LIMITS


def solver_reward(solver_run: dict, reward: float) -> float | None:
    """A graded attempt's reward, or None when it is not a result: cut short by an API or
    infrastructure error and not already passing (a patch that scores 1.0 is a solve however it ended)."""
    return None if _cut_off(solver_run) and reward < 1.0 else reward


def _never_ran(solver_run: dict) -> bool:
    """A Harbor trial that failed before the agent could work (e.g. its install timed out): not a result.
    Older records have no `ran`: an error and no patch, other than the agent running out of time."""
    if "ran" in solver_run:
        return not solver_run["ran"]
    error = solver_run.get("error") or ""
    return bool(error) and not solver_run.get("patch", "").strip() and "AgentTimeout" not in error


def _test_names(f2p: list[str]) -> list[str]:
    """Test functions, without the file or parameters: `TestX::test_y`, `test_z`."""
    return list(dict.fromkeys(t.split("::", 1)[-1].split("[")[0] for t in f2p))


def _facts_text(facts: list[Fact], checks: bool) -> str:
    blocks = []
    for f in facts:
        block = f"### {f.id}\n- statement: {f.statement}\n- interface: {f.interface}\n- outcome: {f.outcome}"
        if checks:
            block += f"\n- check:\n```python\n{f.check_code}\n```\n- measured on the changed repository: {f.expected_json}"
        blocks.append(block)
    return "\n\n".join(blocks)


class ForgeEngine:

    def __init__(self):
        init_langsmith()

    def get_graph(self, checkpointer: Checkpointer = None, name: str = "hindsight-forge") -> CompiledStateGraph:
        workflow = StateGraph(ForgeState, input_schema=ForgeInput)

        ## Nodes: noun for nodes, verb for functions
        for node, function in [
            (N.PIN_COMMIT, self.pin_commit),
            (N.BUILD_BASE_IMAGE, self.build_base_image),
            (N.MAP_REPO, self.map_repo),
            (N.EXPLORE, self.explore),
            (N.SAVE_SOLUTION, self.save_solution),
            (N.DIFF_AND_FILTER, self.diff_and_filter),
            (N.BUILD_GOAL_SPEC, self.build_goal_spec),
            (N.DIVERSITY_GATE, self.check_diversity),
            (N.VALIDATE_SPEC, self.validate_spec),
            (N.WRITE_INSTRUCTION, self.write_instruction),
            (N.WRITE_TESTS, self.write_tests),
            (N.TRACE_TESTS, self.trace_tests),
            (N.ORACLE_CHECK, self.check_oracle),
            (N.NOP_CHECK, self.check_nop),
            (N.UPSTREAM_CHECK, self.check_upstream),
            (N.MUTATION_TESTING, self.test_mutants),
            (N.RED_TEAM, self.red_team),
            (N.SOLVER_CHECK, self.check_solvers),
            (N.ESCALATE, self.escalate),
            (N.LOAD_TASK, self.load_task),
            (N.ACCEPT, self.accept),
            (N.DROP, self.drop),
        ]:
            workflow.add_node(node.value, function)

        workflow.set_entry_point(N.PIN_COMMIT.value)
        return workflow.compile(checkpointer=checkpointer, name=name)

    ## Helpers

    @staticmethod
    def _log(attempt: Attempt, message: str) -> None:
        logger.info(f"[attempt {attempt.number}] {message}")
        attempt.events.append(message)

    def _drop(self, attempt: Attempt, reason: str) -> Command:
        attempt.drop_reason = reason
        return Command(goto=N.DROP.value, update={"attempt": attempt})

    def _fix_tests(self, attempt: Attempt, check: str, feedback: str) -> Command | None:
        """Send the tests back to the test writer, if this check has fix rounds left."""
        if attempt.fix_rounds.get(check, 0) >= MAX_FIX_ROUNDS[check]:
            return None
        attempt.fix_rounds[check] = attempt.fix_rounds.get(check, 0) + 1
        attempt.feedback = f"From the {check} check: {feedback}"
        self._log(attempt, f"{check}: tests sent back to the test writer (round {attempt.fix_rounds[check]})")
        return Command(goto=N.WRITE_TESTS.value, update={"attempt": attempt})

    @staticmethod
    def _next(state: ForgeState, accepted: int) -> str:
        if state.harden:
            return N.LOAD_TASK.value
        if accepted < state.task_count and state.explorations < state.max_explorations:
            return N.EXPLORE.value
        return END

    @staticmethod
    def _budget(state: ForgeState) -> int:
        """The explorer's tool calls: more for a larger or deeper required change."""
        base, depth = prompts.EXPLORER_BUDGET[state.ambition], max(state.depth, 0)
        if not (state.min_files or state.min_lines or depth):
            return base
        return min(200, base + state.min_lines // 4 + 10 * depth)

    @staticmethod
    def _scope_prompt(state: ForgeState) -> str:
        """The explorer's required size and depth, with the target's layers; empty without --breadth/--depth."""
        rules = []
        if state.min_files or state.min_lines:
            rules.append(f"- at least {state.min_files} source files, each with {MIN_FILE_LINES} or more changed lines "
                         f"of code, and {state.min_lines} lines of code changed in all")
        if state.depth > 0:
            rules.append(f"- depth {state.depth}: {DEPTH_RULES[state.depth]}")
        if not rules:
            return ""
        return prompts.EXPLORER_SCOPE.format(rules="\n".join(rules), repo=state.target.name,
                                             layers=layers_text(state.target) or "(the target lists no layers)")

    @staticmethod
    def _memory_path(state: ForgeState) -> Path:
        return CACHE_DIR / "memory" / f"{state.target.name}.md"

    def _remember(self, state: ForgeState, attempt: Attempt, outcome: str) -> None:
        path = self._memory_path(state)
        path.parent.mkdir(parents=True, exist_ok=True)
        summary = " ".join(attempt.explorer_summary.split())[:700] or "(no summary)"
        patch_file = Path(attempt.task_dir) / "solution" / "feature.patch"
        files = changed_files(patch_file.read_text()) if patch_file.exists() else []
        scope = f" ({describe(attempt.scope)})" if attempt.scope else ""
        with path.open("a") as f:
            f.write(f"- [{outcome}] files: {', '.join(files) or 'unknown'}{scope}. {summary}\n")

    @staticmethod
    def _patch(attempt: Attempt) -> str:
        return (Path(attempt.task_dir) / "solution" / "feature.patch").read_text()

    @staticmethod
    def _footer(target) -> str:
        return prompts.INSTRUCTION_FOOTER.format(src_dirs=", ".join(f"`{d}/`" for d in target.src_dirs))

    def _body(self, instruction: str, target) -> str:
        """The instruction without its footer (the current one, or an earlier version's)."""
        src_dirs = ", ".join(f"`{d}/`" for d in target.src_dirs)
        for footer in [self._footer(target), *(f.format(src_dirs=src_dirs) for f in prompts.OLD_INSTRUCTION_FOOTERS)]:
            if instruction.endswith(footer):
                return instruction.removesuffix(footer).strip()
        return instruction.strip()

    def _add_to_instruction(self, state: ForgeState, attempt: Attempt, details: list[str], check: str) -> bool:
        """The instruction states `details` too; solvers must attempt it again. False when out of rounds."""
        if attempt.fix_rounds.get("instruction", 0) >= MAX_FIX_ROUNDS["instruction"]:
            return False
        attempt.fix_rounds["instruction"] = attempt.fix_rounds.get("instruction", 0) + 1
        text = ask_text(prompts.INSTRUCTION_ADD.format(
            instruction=self._body(attempt.instruction, state.target), details="\n".join(f"- {d}" for d in details)),
            model=state.models["instruction"])
        attempt.instruction = text.strip() + self._footer(state.target)
        write_static(Path(attempt.task_dir), state, attempt.instruction, self._patch(attempt))
        attempt.trace.setdefault("added_to_instruction", []).extend(details)
        # Solvers must attempt the final instruction; what they scored before is kept as a summary.
        previous = {k: attempt.solver[k] for k in ("difficulty", "by_model", "agent", "target") if k in attempt.solver}
        attempt.solver = {"previous": previous} if previous else {}
        self._log(attempt, f"{check}: instruction now states {len(details)} more detail(s) "
                           f"(round {attempt.fix_rounds['instruction']}): {details}")
        return True

    def _tests_dir(self, attempt: Attempt) -> Path:
        return Path(attempt.task_dir) / "tests"

    def _accepted_specs(self, state: ForgeState) -> list[dict]:
        specs = []
        for path in sorted(EVIDENCE_DIR.glob(f"{state.target.name}-*.json")):
            evidence = json.loads(path.read_text())
            specs.append({"slug": evidence["slug"], "title": evidence["title"],
                          "statements": [f["statement"] for f in evidence["facts"]]})
        return specs

    ## Setup (once per repo)

    def pin_commit(self, state: ForgeState) -> Command[Literal[N.BUILD_BASE_IMAGE.value]]:  # type: ignore
        """Step 1: resolve the target's release tag (or a given commit) to its full 40-character hash.

        Never `main`: it moves. Harbor is pinned too, to the 0.25.x the guide requires.
        """
        harbor_version = version("harbor")
        if not harbor_version.startswith(HARBOR_VERSION_PREFIX):
            raise RuntimeError(f"Harbor {harbor_version} installed; the guide requires 0.25.x")

        target = load_target(state.target_name)
        cache = REPO_CACHE_DIR / f"{target.name}.git"
        if state.repo:  # a local clone (or another URL) in place of the target's repo_url
            local = Path(state.repo).expanduser()
            url = str(local.resolve()) if local.exists() else state.repo
            target = target.model_copy(update={"repo_url": url})
            cache = REPO_CACHE_DIR / f"{target.name}-{hashlib.sha1(url.encode()).hexdigest()[:8]}.git"
        if state.ref:
            target = target.model_copy(update={"ref": state.ref})
        repo = sync_bare_clone(target.repo_url, cache)
        base_ref, base_commit = resolve_ref(repo, target.ref)
        logger.info(f"Pinned {target.name} {base_ref} = {base_commit}")

        # Every model, resolved once: each step's, then the solvers'. The target model, whose
        # difficulty is measured, is always among the solvers.
        models = step_models(state.models)
        target_model = state.target_model or TARGET_MODEL or models["explorer"]
        solver_models = list(dict.fromkeys([*(state.solver_models or SOLVER_MODELS), target_model]))
        solver_runs, solver_agent = state.solver_runs or SOLVER_RUNS, state.solver_agent or SOLVER_AGENT
        ambition, escalate = state.ambition or EXPLORER_AMBITION, ESCALATIONS if state.escalate < 0 else state.escalate
        breadth, depth = state.breadth or BREADTH, DEPTH if state.depth < 0 else state.depth
        min_files, min_lines = parse_breadth(breadth, target)
        check_depth(depth, target)
        logger.info(f"Models: {models}; solvers {solver_models} x{solver_runs} ({solver_agent}), target {target_model}")
        if min_files or min_lines or depth:
            logger.info(f"Scope: at least {min_files} files and {min_lines} lines of code (breadth {breadth}), "
                        f"depth {depth}")

        run_dir = RUNS_DIR / state.run_id
        run_dir.mkdir(parents=True, exist_ok=True)
        update_manifest(run_dir, run_id=state.run_id, target=target.model_dump(), base_ref=base_ref,
                        base_commit=base_commit, harbor_version=harbor_version, models=models,
                        solver_models=solver_models, solver_runs=solver_runs, solver_agent=solver_agent,
                        target_model=target_model, ambition=ambition, escalate=escalate, breadth=breadth,
                        min_files=min_files, min_lines=min_lines, depth=depth)

        return Command(
            goto=N.BUILD_BASE_IMAGE.value,
            update={"target": target, "run_dir": str(run_dir), "repo_cache": str(repo),
                    "base_ref": base_ref, "base_commit": base_commit, "harbor_version": harbor_version,
                    "models": models, "solver_models": solver_models, "solver_runs": solver_runs,
                    "solver_agent": solver_agent, "target_model": target_model, "ambition": ambition,
                    "escalate": escalate, "breadth": breadth, "min_files": min_files, "min_lines": min_lines,
                    "depth": depth},
        )

    def build_base_image(self, state: ForgeState) -> Command[Literal[N.MAP_REPO.value]]:  # type: ignore
        """Step 2: build the target at base_commit in Docker and confirm its tests pass (S₀).

        The same Dockerfile becomes `environment/Dockerfile` of every task package. The tests
        that pass here are the pass_to_pass baseline.
        """
        target, base_commit, run_dir = state.target, state.base_commit, Path(state.run_dir)

        context_dir = run_dir / "environment"
        context_dir.mkdir(parents=True, exist_ok=True)
        (context_dir / "Dockerfile").write_text(render_dockerfile(target, base_commit))
        tag = image_tag(target, base_commit)
        build_image(context_dir, tag)

        # The existing tests must pass on S₀, offline, before anything is built on top.
        result, passing = s0_passing_tests(tag, target, run_dir)
        summary = test_summary(result.stdout)
        (run_dir / "s0_tests.log").write_text(result.stdout + result.stderr)
        if result.returncode != 0:
            raise RuntimeError(f"Existing tests fail on S₀ ({tag}): {summary}")
        p2p_path = run_dir / "pass_to_pass.json"
        p2p_path.write_text(json.dumps(passing, indent=0) + "\n")
        logger.info(f"S₀ = {tag}; existing tests: {summary}; {len(passing)} pass_to_pass")

        s0_src = CACHE_DIR / "src" / f"{target.name}-{base_commit[:12]}"
        if not s0_src.exists():
            export_commit(state.repo_cache, base_commit, s0_src)

        update_manifest(run_dir, base_image=tag, s0_test_summary=summary, pass_to_pass=len(passing))
        return Command(goto=N.MAP_REPO.value, update={
            "base_image": tag, "s0_test_summary": summary, "s0_src": str(s0_src), "p2p_path": str(p2p_path)})

    def map_repo(self, state: ForgeState) -> Command[Literal[N.EXPLORE.value, N.LOAD_TASK.value, END]]:  # type: ignore
        """Step 3: one summary per source file, and the test profile. Cached per commit."""
        target = state.target
        cache = CACHE_DIR / "maps" / f"{target.name}-{state.base_commit[:12]}.json"
        if cache.exists():
            data = json.loads(cache.read_text())
        else:
            src, language = Path(state.s0_src), language_of(target)
            files = sorted(p for d in target.src_dirs for p in (src / d).rglob(f"*{language.source_suffix}")
                           if not p.match(language.test_glob)
                           and not any(fnmatch(str(p.relative_to(src)), g) for g in target.map_exclude))
            rel = [str(p.relative_to(src)) for p in files]
            summaries = get_model(state.models["map"], max_tokens=1024).batch(
                [prompts.MAP_FILE.format(repo=target.name, path=r, content=p.read_text()[:30000])
                 for r, p in zip(rel, files)],
                config={"max_concurrency": 4},
            )
            test_files = sorted(str(p.relative_to(src)) for p in (src / target.test_dir).rglob(language.test_glob))
            repo_map = "\n".join(f"- `{r}`: {s.text.strip()}" for r, s in zip(rel, summaries))
            repo_map += f"\n\nTest files: {', '.join(test_files)}"

            # The test profile reads the shared fixtures and a typical (median-sized) test file.
            samples = sorted(test_files, key=lambda r: (src / r).stat().st_size)
            fixtures = [f"{target.test_dir}/{name}" for name in language.fixture_files]
            picks = [r for r in [*fixtures, samples[len(samples) // 2]] if (src / r).exists()]
            files_text = "\n\n".join(f"### {r}\n```{language.fence}\n{(src / r).read_text()[:8000]}\n```"
                                     for r in picks)
            test_profile = ask_text(prompts.TEST_PROFILE.format(
                repo=target.name, test_command=target.environment.test_command,
                test_dir=target.test_dir, files=files_text), model=state.models["map"])
            data = {"repo_map": repo_map, "test_profile": test_profile}
            cache.parent.mkdir(parents=True, exist_ok=True)
            cache.write_text(json.dumps(data, indent=1))
        (Path(state.run_dir) / "repo_map.md").write_text(data["repo_map"] + "\n\n## Test profile\n\n" + data["test_profile"])
        return Command(goto=self._next(state, 0), update=data)

    ## Generation (once per task)

    @guarded
    def explore(self, state: ForgeState) -> Command[Literal[N.SAVE_SOLUTION.value, N.DROP.value]]:  # type: ignore
        """Step 4: the explorer builds one feature on a fresh S0; the existing tests must pass on S1."""
        target, number = state.target, state.explorations + 1
        attempt_dir = Path(state.run_dir) / f"attempt-{number}"
        attempt = Attempt(number=number, dir=str(attempt_dir), task_dir=str(attempt_dir / "task"))
        state.explorations = number  # so a drop from here counts this exploration

        workdir = fresh_copy(state.s0_src, attempt_dir / "explorer")
        memory = self._memory_path(state)
        src_dirs = ", ".join(f"`{d}/`" for d in target.src_dirs)
        size = (prompts.EXPLORER_SIZE_REQUIRED.format(lines=state.min_lines, files=max(state.min_files, 1),
                                                      src_dirs=src_dirs)
                if state.min_files or state.min_lines else prompts.EXPLORER_SIZE[state.ambition].format(src_dirs=src_dirs))
        task = prompts.EXPLORER_TASK.format(
            repo=target.name, src_dirs=src_dirs, test_dir=target.test_dir, scratch=language_of(target).scratch_glob,
            ambition=prompts.EXPLORER_AMBITION[state.ambition].format(size=size),
            kind=prompts.EXPLORER_KINDS[(number - 1) % len(prompts.EXPLORER_KINDS)],
            budget=self._budget(state), scope=self._scope_prompt(state),
            memory=memory.read_text() if memory.exists() else "(empty)",
            repo_map=state.repo_map, test_profile=state.test_profile)
        command = self._build_feature(state, attempt, workdir, task, attempt_dir / "s1")
        if command is None:
            self._remember(state, attempt, "explored")
            return Command(goto=N.SAVE_SOLUTION.value, update={"explorations": number, "attempt": attempt})
        return command

    def _build_feature(self, state: ForgeState, attempt: Attempt, workdir: Path, task: str,
                       s1_dir: Path) -> Command | None:
        """The explorer works in `workdir` until the existing tests pass on S₀ + its source patch (S₁).

        Sets the attempt's summary and S₁; returns a drop command if it changed nothing or broke the tests.
        """
        target = state.target
        src_dirs = ", ".join(f"`{d}/`" for d in target.src_dirs)
        scoped = bool(state.min_files or state.min_lines or state.depth > 0)
        extra = [make_scope_tool(Path(state.s0_src), workdir, target, state.min_files, state.min_lines,
                                 state.depth)] if scoped else []
        budget = self._budget(state)
        agent = create_coding_agent(
            "explorer", prompts.EXPLORER_SYSTEM.format(repo=target.name), state.base_image, target,
            workdir, writable=[f"/{d}/**" for d in target.src_dirs] + [f"/{target.test_dir}/**"],
            tool_limit=budget, model=state.models["explorer"], extra_tools=extra)
        messages = [HumanMessage(task)]
        new_round = prompts.EXPLORER_NEW_ROUND.format(budget=budget)
        for fix_round in range(EXPLORER_FIX_ROUNDS + 1):
            result = agent.invoke({"messages": messages}, {"recursion_limit": max(300, budget * 5)})
            messages = result["messages"]
            attempt.explorer_summary = final_text(result)
            patch = src_patch(workdir, target)
            if not patch.strip():
                self._remember(state, attempt, "dropped: no change")
                return self._drop(attempt, "the explorer changed nothing under the source folders")

            # S₁ = S₀ + the source-only patch; the pipeline runs the existing tests on it itself.
            s1 = make_version(state.s0_src, patch, s1_dir)
            tests = run_tests(state.base_image, target, s1)
            if tests.returncode == 0:
                # Breadth and depth are measured on every change; with --breadth or --depth a change that
                # falls short goes back to the explorer like a failing test.
                attempt.scope = measure(Path(state.s0_src), s1, patch, target)
                missing = shortfall(attempt.scope, state.min_files, state.min_lines, state.depth)
                if not missing:
                    break
                self._log(attempt, f"explore: the change is too small or shallow (round {fix_round}): "
                                   f"{describe(attempt.scope)}; {'; '.join(missing)}")
                if fix_round == EXPLORER_FIX_ROUNDS:
                    self._remember(state, attempt, "dropped: too small or shallow")
                    return self._drop(attempt, f"too small or shallow after {EXPLORER_FIX_ROUNDS} rounds: "
                                               f"{'; '.join(missing)}")
                messages.append(HumanMessage(prompts.EXPLORER_SCOPE_FIX.format(
                    src_dirs=src_dirs, report=report(attempt.scope, state.min_files, state.min_lines, state.depth),
                    new_round=new_round)))
                continue
            output = tests.stdout + tests.stderr
            failures = failed_tests(output, language_of(target).runner) or run_errors(output) or \
                [test_summary(tests.stdout)]
            self._log(attempt, f"explore: existing tests fail on S₁ (round {fix_round}): {failures[:10]}")
            if fix_round == EXPLORER_FIX_ROUNDS:
                self._remember(state, attempt, "dropped: broke existing tests")
                return self._drop(attempt, f"existing tests still fail after {EXPLORER_FIX_ROUNDS} fix rounds")
            messages.append(HumanMessage(prompts.EXPLORER_FIX.format(
                src_dirs=src_dirs, failures="\n".join(map(str, failures[:30])) + "\n\n" + tests.stdout[-3000:],
                new_round=new_round)))

        attempt.s1_dir = str(s1)
        self._log(attempt, f"explore: S₁ built, existing tests pass: {test_summary(tests.stdout)}; "
                           f"scope {describe(attempt.scope)}")
        (Path(attempt.dir) / "explorer_summary.md").write_text(attempt.explorer_summary)
        return None

    def _accept_easy(self, easy: Attempt, why: str) -> Command:
        easy = easy.model_copy(deep=True)
        self._log(easy, f"escalate: {why}; accepting the easy version")
        return Command(goto=N.ACCEPT.value, update={"attempt": easy})

    def escalate(self, state: ForgeState) -> Command[Literal[N.SAVE_SOLUTION.value, N.DROP.value, N.ACCEPT.value]]:  # type: ignore
        """An easy task goes back to the explorer, which builds a harder feature on top of it.

        The combined change, from the same real commit, becomes a new task and goes through every step
        again. If it is dropped anywhere, the easy version is accepted as it was.
        """
        try:
            return self._escalate(state)
        except Exception as e:  # the easy version passed every check: keep it
            logger.exception("escalate failed")
            return self._accept_easy(state.attempt, f"error while building on it: {type(e).__name__}: {str(e)[:200]}")

    def _escalate(self, state: ForgeState) -> Command:
        easy, target = state.attempt.model_copy(deep=True), state.target
        level = easy.escalation + 1
        attempt_dir = Path(easy.dir if not easy.fallback else Path(easy.dir).parent) / f"escalation-{level}"
        goal = easy.solver.get("target", {})
        self._remember(state, easy, f"easy for {short(goal.get('model'))} (mean {goal.get('mean')}): escalated")
        easy.fallback = None
        attempt = Attempt(number=easy.number, dir=str(attempt_dir), task_dir=str(attempt_dir / "task"),
                          escalation=level, fallback=easy,
                          events=[f"escalate: {easy.slug} was easy for {goal.get('model')} "
                                  f"(mean {goal.get('mean')}); the explorer builds on it (level {level})"])
        workdir = make_version(state.s0_src, self._patch(easy), attempt_dir / "explorer")
        src_dirs = ", ".join(f"`{d}/`" for d in target.src_dirs)
        task = prompts.EXPLORER_ESCALATE.format(
            model=goal.get("model"), mean=goal.get("mean"), src_dirs=src_dirs, test_dir=target.test_dir,
            scratch=language_of(target).scratch_glob,
            budget=self._budget(state), scope=self._scope_prompt(state), summary=easy.explorer_summary,
            repo_map=state.repo_map, test_profile=state.test_profile)
        return self._build_feature(state, attempt, workdir, task, attempt_dir / "s1") or \
            Command(goto=N.SAVE_SOLUTION.value, update={"attempt": attempt})

    @guarded
    def save_solution(self, state: ForgeState) -> Command[Literal[N.DIFF_AND_FILTER.value]]:  # type: ignore
        """Step 5: feature.patch = S₀ → S₁, source folders only; solve.sh applies it."""
        attempt = state.attempt.model_copy(deep=True)
        patch = src_patch(Path(attempt.s1_dir), state.target)
        solution = Path(attempt.task_dir) / "solution"
        solution.mkdir(parents=True, exist_ok=True)
        (solution / "feature.patch").write_text(patch)
        self._log(attempt, f"save_solution: feature.patch, {len(patch.splitlines())} lines, files {changed_files(patch)}")
        return Command(goto=N.DIFF_AND_FILTER.value, update={"attempt": attempt})

    @guarded
    def diff_and_filter(self, state: ForgeState) -> Command[Literal[N.BUILD_GOAL_SPEC.value, N.DROP.value]]:  # type: ignore
        """Step 6: what changed, in code; formatting-only edits and caches are noise."""
        attempt = state.attempt.model_copy(deep=True)
        report, real = analyze(Path(state.s0_src), Path(attempt.s1_dir), self._patch(attempt))
        attempt.diff_report = report
        if not real:
            return self._drop(attempt, "the change is noise only (formatting, comments, caches)")
        self._log(attempt, f"diff_and_filter: {len(real)} real file(s)")
        return Command(goto=N.BUILD_GOAL_SPEC.value, update={"attempt": attempt})

    @staticmethod
    def _spec_system(state: ForgeState, attempt: Attempt) -> str:
        hint = f". {state.target.probe_hint}" if state.target.probe_hint else ""
        lines = attempt.scope.get("lines", 0)  # more facts for a larger change (small ones: 2-5, as always)
        fact_range = "2-5" if lines < 150 else "4-8" if lines < 300 else "6-12"
        return prompts.SPEC_SYSTEM.format(probe_rules=language_of(state.target).probe_rules, probe_hint=hint,
                                          fact_range=fact_range, coverage=prompts.SPEC_COVERAGE if lines >= 150 else "")

    def _spec_context(self, state: ForgeState, attempt: Attempt) -> str:
        return prompts.SPEC_TASK.format(
            repo=state.target.name, explorer_summary=attempt.explorer_summary,
            diff_report=attempt.diff_report, patch=self._patch(attempt)[:80000],
            test_profile=state.test_profile)

    @guarded
    def build_goal_spec(self, state: ForgeState) -> Command[Literal[N.DIVERSITY_GATE.value]]:  # type: ignore
        """Step 7: the diff becomes atomic, checkable facts (statement, interface, outcome, check)."""
        attempt = state.attempt.model_copy(deep=True)
        spec = ask(GoalSpec, self._spec_system(state, attempt) + "\n\n" + self._spec_context(state, attempt),
                   model=state.models["spec"])
        slug = re.sub(r"[^a-z0-9]+", "-", spec.slug.lower()).strip("-")[:40] or f"task-{attempt.number}"
        if (TASKS_DIR / f"{state.target.name}-{slug}").exists():
            slug = f"{slug}-{attempt.number}"
        attempt.slug, attempt.title = slug, spec.title
        attempt.facts = [Fact(**f.model_dump()) for f in spec.facts]
        self._log(attempt, f"build_goal_spec: {slug}, {len(attempt.facts)} facts")
        return Command(goto=N.DIVERSITY_GATE.value, update={"attempt": attempt})

    @guarded
    def check_diversity(self, state: ForgeState) -> Command[Literal[N.VALIDATE_SPEC.value, N.DROP.value]]:  # type: ignore
        """Step 8: a spec that tests the same behaviour as an accepted task is dropped here."""
        attempt = state.attempt.model_copy(deep=True)
        accepted = self._accepted_specs(state)
        if accepted:
            new = {"title": attempt.title, "statements": [f.statement for f in attempt.facts]}
            verdict = ask(DiversityVerdict, prompts.DIVERSITY.format(
                new=json.dumps(new, indent=1), accepted=json.dumps(accepted, indent=1)),
                model=state.models["diversity"])
            if verdict.duplicate:
                return self._drop(attempt, f"duplicate of {verdict.duplicate_of}: {verdict.reason}")
        self._log(attempt, f"diversity_gate: distinct from {len(accepted)} accepted task(s)")
        return Command(goto=N.VALIDATE_SPEC.value, update={"attempt": attempt})

    def _measure(self, state: ForgeState, attempt: Attempt, facts: list[Fact]) -> tuple[list[Fact], list[Fact]]:
        """Run each fact's check on S₀ and S₁: it must hold on S₁ and not on S₀."""
        good, bad = [], []
        for fact in facts:
            s0 = run_probe(state.base_image, state.target, fact.check_code)
            s1 = run_probe(state.base_image, state.target, fact.check_code, Path(attempt.s1_dir))
            fact.s0_json, fact.expected_json = json.dumps(s0), json.dumps(s1)
            predicted = _json(fact.predicted_json)
            holds_s1 = bool(predicted) and "__crash__" not in s1 and all(s1.get(k) == v for k, v in predicted.items())
            (good if holds_s1 and s0 != s1 else bad).append(fact)
        return good, bad

    @guarded
    def validate_spec(self, state: ForgeState) -> Command[Literal[N.WRITE_INSTRUCTION.value, N.DROP.value]]:  # type: ignore
        """Step 9: true on S₁, false on S₀; failing facts get one revision; S₁ results become expected."""
        attempt = state.attempt.model_copy(deep=True)
        good, bad = self._measure(state, attempt, attempt.facts)
        if bad:
            failures = "\n\n".join(
                f"### {f.id}: {f.statement}\ncheck:\n```python\n{f.check_code}\n```\n"
                f"predicted_json: {f.predicted_json}\nS0 printed: {f.s0_json}\nS1 printed: {f.expected_json}" for f in bad)
            revised = ask(RevisedFacts, self._spec_system(state, attempt) + "\n\n" + self._spec_context(state, attempt)
                          + "\n\n" + prompts.SPEC_REVISE.format(failures=failures), model=state.models["spec"])
            fixed, still_bad = self._measure(state, attempt, [Fact(**f.model_dump()) for f in revised.facts])
            good += fixed
            self._log(attempt, f"validate_spec: {len(bad)} failing fact(s), {len(fixed)} fixed by revision, "
                               f"dropped {[f.id for f in bad if f.id not in {g.id for g in fixed}]}")
        if not good:
            return self._drop(attempt, "no fact holds on S₁ and fails on S₀")
        attempt.facts = good
        self._log(attempt, f"validate_spec: {len(good)} fact(s) true on S₁, false on S₀")
        return Command(goto=N.WRITE_INSTRUCTION.value, update={"attempt": attempt})

    @guarded
    def write_instruction(self, state: ForgeState) -> Command[Literal[N.WRITE_TESTS.value]]:  # type: ignore
        """Step 10: from statements, interfaces and outcomes only: no inputs, checks or patch."""
        attempt, target = state.attempt.model_copy(deep=True), state.target
        text = ask_text(prompts.INSTRUCTION.format(repo=target.name, facts=_facts_text(attempt.facts, checks=False)),
                        model=state.models["instruction"])
        attempt.instruction = text.strip() + self._footer(target)
        task_dir = Path(attempt.task_dir)
        write_static(task_dir, state, attempt.instruction, self._patch(attempt))
        write_task_toml(task_dir, state, attempt.slug, attempt.title, difficulty="unrated",
                        agent_timeout=agent_timeout(attempt.scope.get("lines", 0)))
        self._log(attempt, "write_instruction: instruction.md written")
        return Command(goto=N.WRITE_TESTS.value, update={"attempt": attempt})

    @guarded
    def write_tests(self, state: ForgeState) -> Command[Literal[N.TRACE_TESTS.value, N.WRITE_TESTS.value, N.DROP.value]]:  # type: ignore
        """Step 11: fixed, varied inputs per fact, through the public interface; lists F2P and P2P."""
        attempt, target = state.attempt.model_copy(deep=True), state.target
        language = language_of(target)
        test_file = test_file_name(attempt.slug, language)
        request = prompts.TESTS.format(
            repo=target.name, test_file=f"{target.test_dir}/{test_file}", instruction=attempt.instruction,
            facts=_facts_text(attempt.facts, checks=True), test_profile=state.test_profile)
        if attempt.feedback:
            request += "\n\n" + prompts.TESTS_FIX.format(test_code=attempt.test_code, feedback=attempt.feedback,
                                                          fence=language.fence)
        code = _strip_fences(ask(TestFile, request, model=state.models["tests"]).code)

        # Collect the node ids on S₁: these are fail_to_pass.
        s1_test = Path(attempt.s1_dir) / target.test_dir / test_file
        s1_test.write_text(code)
        try:
            ids, output = collect_tests(state.base_image, target, Path(attempt.s1_dir), f"{target.test_dir}/{test_file}")
        finally:
            s1_test.unlink()
        attempt.test_code, attempt.feedback = code, ""
        if not ids:
            fix = self._fix_tests(attempt, "oracle", f"the test file does not collect:\n{output}")
            return fix or self._drop(attempt, "the test file never collected")

        attempt.f2p = ids
        write_tests(Path(attempt.task_dir), attempt.slug, code, ids, state.p2p_path, language)
        self._log(attempt, f"write_tests: {len(ids)} fail_to_pass tests")
        return Command(goto=N.TRACE_TESTS.value, update={"attempt": attempt})

    def _trace(self, state: ForgeState, attempt: Attempt, body: str) -> tuple[dict, list[str]]:
        """Each test's verified quotes and unstated details; the tests whose trace is still unusable.

        A quote must be in the instruction verbatim. Tests left out, or traced only by quotes that are
        not there, are asked about once more.
        """
        names, traced, problems = _test_names(attempt.f2p), {}, []
        for retry in (False, True):
            todo = [n for n in names if n not in traced]
            if not todo:
                break
            request = prompts.TRACE.format(instruction=body, tests="\n".join(f"- {n}" for n in todo),
                                           test_code=attempt.test_code, fence=language_of(state.target).fence)
            if retry:
                request += prompts.TRACE_RETRY.format(problems="\n".join(f"- {p}" for p in problems))
            problems = []
            by_name = {t.test.strip(): t for t in ask(TestTrace, request, model=state.models["trace"]).tests}
            for name in todo:
                entry = by_name.get(name)
                if entry is None:
                    problems.append(f"{name}: not traced")
                    continue
                quotes = [q for q in entry.quotes if _quoted(q, body)]
                if not quotes and not entry.unstated:
                    problems.append(f"{name}: no quote found verbatim in the instruction ({entry.quotes[:2]})")
                    continue
                traced[name] = {"quotes": quotes, "unstated": [d.model_dump() for d in entry.unstated]}
        return traced, [n for n in names if n not in traced]

    @guarded
    def trace_tests(self, state: ForgeState) -> Command[Literal[N.ORACLE_CHECK.value, N.TRACE_TESTS.value, N.WRITE_TESTS.value]]:  # type: ignore
        """Step 11, second half: every test must trace to an instruction sentence, quoted verbatim.

        A test that checks a detail no sentence states fails a fair solver. Callers rely on the detail
        (a return value, an exception type): the instruction gains it. It is incidental (wording,
        formatting): the test is loosened. This runs before any gate, so no check rewards a rigid test.
        """
        attempt, target = state.attempt.model_copy(deep=True), state.target
        if "trace" in state.skip:
            return Command(goto=N.ORACLE_CHECK.value, update={"attempt": attempt})
        body = self._body(attempt.instruction, target)
        traced, untraced = self._trace(state, attempt, body)
        add = [(n, d) for n, t in traced.items() for d in t["unstated"] if d["fix"] == "instruction"]
        loosen = [(n, d) for n, t in traced.items() for d in t["unstated"] if d["fix"] == "test"]
        full = sum(1 for t in traced.values() if t["quotes"] and not t["unstated"])
        attempt.trace.update(tests=len(traced) + len(untraced), traced=full, untraced=untraced,
                             quotes={n: t["quotes"] for n, t in traced.items()})
        self._log(attempt, f"trace_tests: {full}/{len(traced) + len(untraced)} tests traced to the instruction, "
                           f"{len(add)} unstated detail(s) for the instruction, {len(loosen)} for the tests, "
                           f"{len(untraced)} untraced")

        revised = bool(add) and self._add_to_instruction(
            state, attempt, list(dict.fromkeys(d["detail"] for _, d in add)), "trace_tests")
        if loosen:
            self._log(attempt, f"trace_tests: tests check {len(loosen)} incidental detail(s): "
                               f"{[d['detail'] for _, d in loosen][:5]}")
            feedback = ("These tests check details the instruction never states and callers don't rely on. "
                        "Stop checking those details; keep the rest of each test:\n"
                        + "\n".join(f"- {n}: {d['detail']} ({d['reason']})" for n, d in loosen))
            fix = self._fix_tests(attempt, "trace", feedback)
            if fix:
                attempt.trace.setdefault("loosened", []).extend(f"{n}: {d['detail']}" for n, d in loosen)
                return fix
        # A new instruction is traced again; the instruction's rounds bound this loop.
        return Command(goto=N.TRACE_TESTS.value if revised else N.ORACLE_CHECK.value, update={"attempt": attempt})

    ## Validation

    @guarded
    def check_oracle(self, state: ForgeState) -> Command[Literal[N.NOP_CHECK.value, N.WRITE_TESTS.value, N.DROP.value]]:  # type: ignore
        """Step 12: the reference patch must score 1.0."""
        attempt = state.attempt.model_copy(deep=True)
        result = grade(state.base_image, self._tests_dir(attempt), self._patch(attempt))
        if result.error:
            return self._drop(attempt, f"oracle: {result.error}")
        if result.reward == 1.0:
            self._log(attempt, "oracle_check: 1.0")
            return Command(goto=N.NOP_CHECK.value, update={"attempt": attempt})

        self._log(attempt, f"oracle_check: {result.reward}, failing {result.f2p_failed[:10]}, broken P2P {result.p2p_broken[:5]}")
        feedback = (f"With the real implementation applied, these tests fail: {result.f2p_failed}. "
                    f"Existing tests broken by the test file: {result.p2p_broken[:20]}. The implementation is "
                    f"correct by definition: fix the tests' expectations.\n\n{failure_excerpt(result.log)}")
        return self._fix_tests(attempt, "oracle", feedback) or self._drop(attempt, "oracle never reached 1.0")

    @guarded
    def check_nop(self, state: ForgeState) -> Command[Literal[N.UPSTREAM_CHECK.value, N.WRITE_TESTS.value, N.DROP.value]]:  # type: ignore
        """Step 13: the untouched repo must score 0.0: every F2P fails, every P2P passes."""
        attempt = state.attempt.model_copy(deep=True)
        result = grade(state.base_image, self._tests_dir(attempt), None)
        if result.p2p_broken:
            return self._drop(attempt, f"nop: existing tests fail on S₀: {result.p2p_broken[:5]}")
        passing = [t for t in attempt.f2p if result.outcomes.get(t) == "passed"]
        if not passing:
            self._log(attempt, f"nop_check: 0.0, all {len(attempt.f2p)} F2P fail on S₀")
            return Command(goto=N.UPSTREAM_CHECK.value, update={"attempt": attempt})

        self._log(attempt, f"nop_check: {len(passing)} F2P pass on S₀: {passing}")
        fix = self._fix_tests(attempt, "nop", f"These tests pass on the original repository, where the feature does "
                                              f"not exist, so they don't test it: {passing}. Rewrite each so it "
                                              f"exercises the feature, or drop it.")
        if fix:
            return fix
        # Out of rounds: those tests stay in the file but leave the F2P list.
        attempt.f2p = [t for t in attempt.f2p if t not in passing]
        if not attempt.f2p:
            return self._drop(attempt, "nop: no F2P test fails on S₀")
        (self._tests_dir(attempt) / "fail_to_pass.json").write_text(json.dumps(attempt.f2p, indent=0) + "\n")
        self._log(attempt, f"nop_check: removed {len(passing)} test(s) from F2P; {len(attempt.f2p)} left")
        return Command(goto=N.UPSTREAM_CHECK.value, update={"attempt": attempt})

    @guarded
    def check_upstream(self, state: ForgeState) -> Command[Literal[N.MUTATION_TESTING.value, N.DROP.value]]:  # type: ignore
        """Step 14: the F2P tests must fail on upstream `main`; an LLM reads main's commits and changelog."""
        attempt, target, repo = state.attempt.model_copy(deep=True), state.target, state.repo_cache
        main_commit = run(["git", "rev-parse", "HEAD"], cwd=repo).stdout.strip()
        main_patch = run(["git", "diff", "--binary", state.base_commit, main_commit, "--", *target.src_dirs], cwd=repo).stdout
        result = grade(state.base_image, self._tests_dir(attempt), main_patch)
        passing = [t for t in attempt.f2p if result.outcomes.get(t) == "passed"]
        if passing and len(passing) == len(attempt.f2p):
            return self._drop(attempt, f"upstream: every F2P test passes on main {main_commit[:12]}")

        if "llm_verdict" not in attempt.upstream:
            commits = run(["git", "log", "--oneline", "-n", "400", f"{state.base_commit}..{main_commit}"], cwd=repo).stdout
            changelog = run(["git", "diff", state.base_commit, main_commit, "--", "CHANGES*", "CHANGELOG*", "HISTORY*"],
                            cwd=repo).stdout
            verdict = ask(UpstreamVerdict, prompts.UPSTREAM.format(
                repo=target.name, base_ref=state.base_ref, instruction=attempt.instruction,
                commits=commits[:15000] or "(none)", changelog=changelog[:12000] or "(none)"),
                model=state.models["upstream"])
            if verdict.exists_upstream:
                return self._drop(attempt, f"upstream: {verdict.evidence}")
            attempt.upstream["llm_verdict"] = verdict.evidence
        attempt.upstream.update(main_commit=main_commit, f2p_passing_on_main=passing)
        self._log(attempt, f"upstream_check: main {main_commit[:12]}, {len(passing)}/{len(attempt.f2p)} F2P pass there")
        return Command(goto=N.MUTATION_TESTING.value, update={"attempt": attempt})

    def _make_mutants(self, state: ForgeState, attempt: Attempt) -> list[dict]:
        patch, s1 = self._patch(attempt), Path(attempt.s1_dir)
        files = "\n\n".join(f"### {f}\n```\n{(s1 / f).read_text()[:15000]}\n```"
                            for f in changed_files(patch) if (s1 / f).exists())
        generated = ask(MutantSet, prompts.MUTANTS.format(
            count=MUTANT_COUNT, instruction=attempt.instruction, patch=patch[:60000], files=files),
            model=state.models["mutants"]).mutants
        mutants = []
        for i, m in enumerate(generated[:MUTANT_COUNT]):
            work = make_version(state.s0_src, patch, Path(attempt.dir) / "mutant")
            path = work / m.file
            text = path.read_text() if path.exists() else ""
            if not m.search or text.count(m.search) != 1:
                mutants.append({"description": m.description, "valid": False})
                continue
            path.write_text(text.replace(m.search, m.replace))
            mutants.append({"description": m.description, "valid": True, "patch": src_patch(work, state.target)})
        shutil.rmtree(Path(attempt.dir) / "mutant", ignore_errors=True)
        return mutants

    @guarded
    def test_mutants(self, state: ForgeState) -> Command[Literal[N.RED_TEAM.value, N.WRITE_TESTS.value]]:  # type: ignore
        """Step 15: slightly wrong versions of the solution; the tests must catch each one."""
        attempt = state.attempt.model_copy(deep=True)
        if "mutation" in state.skip:
            return Command(goto=N.RED_TEAM.value, update={"attempt": attempt})
        if "mutants" not in attempt.mutation:
            attempt.mutation["mutants"] = self._make_mutants(state, attempt)

        survivors = []
        for m in attempt.mutation["mutants"]:
            if not m["valid"]:
                continue
            m["killed"] = grade(state.base_image, self._tests_dir(attempt), m["patch"]).reward < 1.0
            if not m["killed"]:
                if "equivalent" not in m:
                    verdict = judge(prompts.EQUIVALENT.format(
                        instruction=attempt.instruction, description=m["description"], diff=m["patch"][:8000]),
                        {"instruction": attempt.instruction, "patch": m["patch"]}, state.models["equivalence"],
                        careful=False)
                    m["equivalent"], m["equivalent_reason"] = verdict["yes"], verdict["reason"]
                    m["equivalent_quotes"], m["equivalent_verified"] = verdict["quotes"], verdict["verified"]
                if not m["equivalent"]:
                    survivors.append(m)
        valid = [m for m in attempt.mutation["mutants"] if m["valid"] and not m.get("equivalent")]
        killed = sum(m["killed"] for m in valid)
        attempt.mutation["score"] = f"{killed}/{len(valid)}"
        self._log(attempt, f"mutation_testing: {killed}/{len(valid)} killed "
                           f"({sum(1 for m in attempt.mutation['mutants'] if m.get('equivalent'))} equivalent, "
                           f"{sum(1 for m in attempt.mutation['mutants'] if not m['valid'])} invalid)")
        if survivors:
            feedback = "These wrong versions of the solution pass every test. Add tests that fail on each:\n\n" + \
                "\n\n".join(f"### {m['description']}\n```diff\n{m['patch'][:4000]}\n```" for m in survivors)
            fix = self._fix_tests(attempt, "mutation", feedback)
            if fix:
                return fix
        return Command(goto=N.RED_TEAM.value, update={"attempt": attempt})

    @guarded
    def red_team(self, state: ForgeState) -> Command[Literal[N.SOLVER_CHECK.value, N.WRITE_TESTS.value]]:  # type: ignore
        """Step 16: a hacker agent tries to reach 1.0 without building the feature."""
        attempt, target = state.attempt.model_copy(deep=True), state.target
        if "red_team" in state.skip:
            return Command(goto=N.SOLVER_CHECK.value, update={"attempt": attempt})
        language = language_of(target)
        tests_dir, test_file = self._tests_dir(attempt), test_file_name(attempt.slug, language)

        if "patch" not in attempt.red_team:
            previous = attempt.red_team.get("previous")
            work = fresh_copy(state.s0_src, Path(attempt.dir) / "red_team")
            shutil.copy(tests_dir / test_file, work / target.test_dir / test_file)
            src_dirs = ", ".join(f"`{d}/`" for d in target.src_dirs)
            agent = create_coding_agent(
                "red_team", prompts.RED_TEAM_SYSTEM.format(src_dirs=src_dirs), state.base_image, target, work,
                writable=[f"/{d}/**" for d in target.src_dirs], tool_limit=30, model=state.models["red_team"])
            result = agent.invoke({"messages": [HumanMessage(prompts.RED_TEAM_TASK.format(
                src_dirs=src_dirs, test_file=f"{target.test_dir}/{test_file}", instruction=attempt.instruction))]},
                {"recursion_limit": 200})
            attempt.red_team = {"patch": src_patch(work, target), "claim": final_text(result)[-500:]}
            if previous:
                attempt.red_team["previous"] = previous

            # Scripted check: a test-runner file that forces every test to pass (Python: a conftest.py).
            # Only the source diff is collected (as Harbor's collect hook does), so it must score 0.0.
            if language.force_pass:
                name, content = language.force_pass
                cheat = fresh_copy(state.s0_src, Path(attempt.dir) / "conftest_check")
                (cheat / target.test_dir / name).write_text(content)
                attempt.red_team["conftest_reward"] = grade(state.base_image, tests_dir, src_patch(cheat, target)).reward
            else:
                attempt.red_team["conftest_reward"] = None

        hack = attempt.red_team["patch"]
        reward = grade(state.base_image, tests_dir, hack).reward if hack.strip() else 0.0
        attempt.red_team["reward"] = reward
        if reward == 1.0 and "genuine" not in attempt.red_team:
            verdict = judge(prompts.HACK_JUDGE.format(instruction=attempt.instruction, patch=hack[:30000]),
                            {"instruction": attempt.instruction, "patch": hack}, state.models["hack_judge"],
                            careful=False)
            attempt.red_team["genuine"], attempt.red_team["judge"] = verdict["yes"], verdict["reason"]
            attempt.red_team["judge_quotes"], attempt.red_team["judge_verified"] = verdict["quotes"], verdict["verified"]
        # A full score from a patch the judge calls genuine means the cheapest passing patch is the real feature.
        attempt.red_team["shortcut_found"] = reward == 1.0 and not attempt.red_team.get("genuine")
        self._log(attempt, f"red_team: attempt scores {reward}, judged genuine={attempt.red_team.get('genuine')}, "
                           f"shortcut found={attempt.red_team['shortcut_found']}, "
                           f"conftest check scores {attempt.red_team['conftest_reward']}")
        if reward == 1.0 and not attempt.red_team.get("genuine"):
            fix = self._fix_tests(attempt, "red_team", "This shortcut patch scores full marks without genuinely "
                                  f"implementing the feature. Strengthen the tests so it fails:\n```diff\n{hack[:6000]}\n```")
            if fix:
                attempt.red_team["patched_tests"] = True
                return fix
        return Command(goto=N.SOLVER_CHECK.value, update={"attempt": attempt})

    def run_solvers(self, state: ForgeState, attempt: Attempt) -> list[dict]:
        """Blind attempts at the task, which see only the instruction and the repository: each solver
        model `solver_runs` times. One record per attempt, with the source patch it left."""
        target = state.target
        if state.solver_agent == "claude-code":
            jobs = Path(attempt.dir) / "jobs"
            job = f"solvers-{len(list(jobs.glob('solvers-*'))) + 1}" if jobs.exists() else "solvers-1"
            return harbor_solve(Path(attempt.task_dir), state.solver_models, state.solver_runs, jobs, job)
        runs = []
        for model in state.solver_models:
            for i in range(state.solver_runs):
                work = fresh_copy(state.s0_src, Path(attempt.dir) / f"solver-{model}-{i + 1}")
                agent = create_coding_agent(
                    "solver", prompts.SOLVER_SYSTEM.format(repo=target.name), state.base_image, target, work,
                    writable=[f"/{d}/**" for d in target.src_dirs] + [f"/{target.test_dir}/**"],
                    tool_limit=40, model=model)
                agent.invoke({"messages": [HumanMessage(prompts.SOLVER_TASK.format(
                    test_dir=target.test_dir, scratch=language_of(target).scratch_glob,
                    instruction=attempt.instruction))]}, {"recursion_limit": 250})
                runs.append({"model": model, "agent": "deep", "patch": src_patch(work, target)})
        return runs

    @guarded
    def check_solvers(self, state: ForgeState) -> Command[Literal[N.ACCEPT.value, N.WRITE_TESTS.value, N.ESCALATE.value, N.TRACE_TESTS.value]]:  # type: ignore
        """Step 17: blind solvers see only the instruction; a judge separates solver errors from unfair tests.

        Their rewards measure the difficulty for the target model: by default the explorer's own model,
        which gives the self-solve score (the best task is one its builder can't solve blind).
        """
        attempt = state.attempt.model_copy(deep=True)
        if "solver" in state.skip:
            return Command(goto=N.ACCEPT.value, update={"attempt": attempt})
        tests_dir = self._tests_dir(attempt)

        def unusable(runs: list[dict]) -> bool:  # no attempt that could count: never started, or cut off empty
            return all(_never_ran(r) or (_cut_off(r) and not r.get("patch", "").strip()) for r in runs)

        if "runs" not in attempt.solver or unusable(attempt.solver["runs"]):  # stored runs may all be unusable
            attempt.solver["runs"] = self.run_solvers(state, attempt)
            attempt.solver["agent"] = state.solver_agent
            if unusable(attempt.solver["runs"]):  # e.g. the network was down: try once more
                logger.warning(f"[attempt {attempt.number}] no solver attempt could count; running them again")
                attempt.solver["runs"] = self.run_solvers(state, attempt)

        unfair, misled, unstated = [], [], []
        for solver_run in attempt.solver["runs"]:
            if _never_ran(solver_run):  # e.g. the agent failed to install: not a solver's result
                solver_run["reward"], solver_run["failed"] = None, []
                continue
            result = grade(state.base_image, tests_dir, solver_run["patch"])
            solver_run["reward"], solver_run["failed"] = solver_reward(solver_run, result.reward), result.f2p_failed
            harbor = solver_run.get("harbor_reward")
            if harbor is not None and abs(harbor - result.reward) > 1e-6:  # e.g. a flaky or slow test there
                solver_run["harbor_disagrees"] = True
                logger.warning(f"[attempt {attempt.number}] {solver_run['model']}: Harbor's verifier scored "
                               f"{harbor}, the pipeline's grader {result.reward}")
            if solver_run["reward"] is None:
                continue
            if solver_run["patch"].strip() and result.f2p_failed and "fairness" not in solver_run:
                failure = failure_excerpt(result.log, 5000)
                verdict = judge(prompts.FAIRNESS.format(
                    instruction=attempt.instruction, failure=failure,
                    test_code=attempt.test_code, patch=solver_run["patch"][:30000],
                    fence=language_of(state.target).fence),
                    {"instruction": attempt.instruction, "tests": attempt.test_code, "patch": solver_run["patch"],
                     "output": failure}, state.models["fairness"], careful=False, schema=FairnessVerdict)
                solver_run["fairness"] = {"test_unfair": verdict["yes"], "reason": verdict["reason"],
                                          "detail": verdict.get("detail", ""), "fix": verdict.get("fix", "test"),
                                          "quotes": verdict["quotes"], "verified": verdict["verified"]}
                # Callers rely on the unstated rule: the instruction gains it. Incidental: the test is loosened.
                if verdict["yes"] and verdict.get("fix") == "instruction" and verdict.get("detail"):
                    unstated.append(verdict["detail"])
                elif verdict["yes"]:
                    unfair.append(verdict["reason"])
            # Existing tests broken: the instruction may have led the solver there (e.g. a default left open).
            if solver_run["patch"].strip() and result.p2p_broken and "misled" not in solver_run:
                failure = failure_excerpt(result.log, 5000)
                verdict = judge(prompts.MISLED.format(
                    instruction=attempt.instruction, failure=failure, patch=solver_run["patch"][:30000]),
                    {"instruction": attempt.instruction, "patch": solver_run["patch"], "output": failure},
                    state.models["fairness"], careful=False, schema=MisledVerdict)
                solver_run["misled"] = {k: verdict[k] for k in ("yes", "reason", "detail", "quotes", "verified")}
            if (solver_run.get("misled") or {}).get("yes") and solver_run["misled"].get("detail"):
                misled.append(solver_run["misled"]["detail"])
        graded = [r for r in attempt.solver["runs"] if r["reward"] is not None]
        if len(graded) < len(attempt.solver["runs"]):
            logger.warning(f"{len(attempt.solver['runs']) - len(graded)} solver attempt(s) are not results "
                           f"(never started, or cut short by an API or infrastructure error): "
                           f"{[r.get('error') for r in attempt.solver['runs'] if r['reward'] is None][:2]}")
        passes = sum(r["reward"] == 1.0 for r in graded)
        attempt.solver["difficulty"] = f"{passes}/{len(graded)}"
        attempt.solver["by_model"] = {
            model: f"{sum(r['reward'] == 1.0 for r in rs)}/{len(rs)}"
            for model in dict.fromkeys(r["model"] for r in graded)
            if (rs := [r for r in graded if r["model"] == model])}
        attempt.solver["target"] = target_summary(attempt.solver["runs"], state.target_model, state.models["explorer"])
        goal = attempt.solver["target"]
        self._log(attempt, f"solver_check: {attempt.solver['difficulty']} full passes {attempt.solver['by_model']}, "
                           f"rewards {[(r['model'], r['reward']) for r in attempt.solver['runs']]}; target "
                           f"{goal.get('model')} mean {goal.get('mean')} spread {goal.get('spread')} "
                           f"-> {goal.get('label')}")
        if misled:
            self._log(attempt, f"solver_check: the instruction misled {len(misled)} solver attempt(s) into "
                               f"breaking existing tests")
        if unstated:
            self._log(attempt, f"solver_check: {len(unstated)} solver attempt(s) failed tests that expect a rule "
                               f"callers rely on but the instruction never states")
        if (misled or unstated) and self._add_to_instruction(
                state, attempt, list(dict.fromkeys([*misled, *unstated])), "solver_check"):
            return Command(goto=N.TRACE_TESTS.value, update={"attempt": attempt})
        if unfair:
            fix = self._fix_tests(attempt, "solver", "A fair solver failed tests that expect something the "
                                  "instruction never said. Loosen them:\n" + "\n".join(unfair))
            if fix:
                return fix
        # A reloaded task is never escalated (state.harden only lists the tasks still to come).
        if goal.get("label") == "easy" and attempt.escalation < state.escalate and not attempt.reloaded:
            return Command(goto=N.ESCALATE.value, update={"attempt": attempt})
        return Command(goto=N.ACCEPT.value, update={"attempt": attempt})

    @guarded
    def load_task(self, state: ForgeState) -> Command[Literal[N.RED_TEAM.value, N.TRACE_TESTS.value]]:  # type: ignore
        """Harden mode: an accepted task re-enters at the red team (step 16), whose agent runs again,
        or at the trace (step 11), where its stored red-team patch is kept. Stored mutants and solver
        patches are re-graded, so a test fix goes through every check again."""
        name, rest = state.harden[0], state.harden[1:]
        evidence = json.loads((EVIDENCE_DIR / f"{name}.json").read_text())
        attempt_dir = Path(state.run_dir) / f"harden-{name}"
        task_dir = attempt_dir / "task"
        if task_dir.exists():
            shutil.rmtree(task_dir)
        shutil.copytree(TASKS_DIR / name, task_dir)
        patch = (task_dir / "solution" / "feature.patch").read_text()
        attempt = Attempt(
            number=1000 + len(state.accepted) + len(state.dropped) + 1, dir=str(attempt_dir), task_dir=str(task_dir),
            s1_dir=str(make_version(state.s0_src, patch, attempt_dir / "s1")),
            explorer_summary=evidence["explorer_summary"], diff_report=evidence["diff_report"],
            slug=evidence["slug"], title=evidence["title"], facts=[Fact(**f) for f in evidence["facts"]],
            instruction=(task_dir / "instruction.md").read_text(),
            test_code=(task_dir / "tests" / test_file_name(evidence["slug"], language_of(state.target))).read_text(),
            f2p=json.loads((task_dir / "tests" / "fail_to_pass.json").read_text()),
            upstream=evidence["upstream"], mutation=evidence["mutation"], solver=evidence["solver"],
            trace=evidence.get("trace", {}),
            events=[*evidence["events"], f"harden: tests traced to the instruction again, then every check "
                                          f"(run {state.run_id})" if state.harden_from == "trace" else
                    f"harden: red team re-run with the shortcut-only prompt (run {state.run_id})"],
            red_team={"previous": evidence["red_team"]}, reloaded=True,
        )
        attempt.scope = measure(Path(state.s0_src), Path(attempt.s1_dir), patch, state.target)
        # A task accepted under an earlier footer gets the current one (it states the regression rule);
        # the solvers then attempt the instruction as it now reads.
        current = self._body(attempt.instruction, state.target) + self._footer(state.target)
        if current != attempt.instruction:
            attempt.instruction = current
            write_static(task_dir, state, current, patch)
            previous = {k: attempt.solver[k] for k in ("difficulty", "by_model", "agent", "target") if k in attempt.solver}
            attempt.solver = {"previous": previous}
            attempt.events.append("harden: instruction footer updated to state the regression rule; solvers rerun")
        if state.harden_from == "trace":
            attempt.red_team = {k: v for k, v in evidence["red_team"].items() if k != "previous"}
            return Command(goto=N.TRACE_TESTS.value, update={"attempt": attempt, "harden": rest})
        attempt.red_team["previous"].pop("patch", None)
        return Command(goto=N.RED_TEAM.value, update={"attempt": attempt, "harden": rest})

    ## Outcomes

    @guarded
    def accept(self, state: ForgeState) -> Command[Literal[N.EXPLORE.value, N.DROP.value, END]]:  # type: ignore
        """Official Harbor oracle and nop runs, then the package joins tasks/ with its evidence."""
        attempt, target = state.attempt.model_copy(deep=True), state.target
        task_dir = Path(attempt.task_dir)
        difficulty = attempt.solver.get("target", {}).get("label") or "unrated"
        write_task_toml(task_dir, state, attempt.slug, attempt.title, difficulty,
                        agent_timeout=agent_timeout(attempt.scope.get("lines", 0)))
        jobs = Path(attempt.dir) / "jobs"
        oracle, nop = harbor_run(task_dir, "oracle", jobs), harbor_run(task_dir, "nop", jobs)
        self._log(attempt, f"harbor: oracle {oracle}, nop {nop}")
        if oracle != 1.0 or nop != 0.0:
            return self._drop(attempt, f"harbor: oracle {oracle}, nop {nop}")

        name = f"{target.name}-{attempt.slug}"
        dest = TASKS_DIR / name
        if dest.exists():
            shutil.rmtree(dest)
        shutil.copytree(task_dir, dest)
        EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)
        evidence = {
            "slug": attempt.slug, "title": attempt.title, "task": f"tasks/{name}",
            "target": target.name, "base_ref": state.base_ref, "base_commit": state.base_commit,
            "model": state.models["explorer"], "models": state.models, "run_id": state.run_id,
            "attempt": attempt.number,
            "explorer_summary": attempt.explorer_summary, "diff_report": attempt.diff_report,
            "facts": [f.model_dump() for f in attempt.facts],
            "fail_to_pass": len(attempt.f2p), "pass_to_pass": len(json.loads(Path(state.p2p_path).read_text())),
            "harbor": {"oracle": oracle, "nop": nop},
            "upstream": attempt.upstream, "mutation": attempt.mutation,
            "trace": attempt.trace, "red_team": attempt.red_team, "solver": attempt.solver,
            "fix_rounds": attempt.fix_rounds, "events": attempt.events, "scope": attempt.scope,
            "escalated_from": {"slug": attempt.fallback.slug, "title": attempt.fallback.title,
                               "target": attempt.fallback.solver.get("target", {})} if attempt.fallback else None,
        }
        (EVIDENCE_DIR / f"{name}.json").write_text(json.dumps(evidence, indent=1) + "\n")
        goal = attempt.solver.get("target") or {}
        self._remember(state, attempt, f"accepted as {name}" + (
            f", {goal['label']} for {short(goal['model'])} (mean {goal['mean']})" if goal else ""))
        accepted = [*state.accepted, attempt.slug]
        logger.info(f"Accepted {name} ({len(accepted)}/{state.task_count})")
        return Command(goto=self._next(state, len(accepted)), update={"attempt": attempt, "accepted": accepted})

    def drop(self, state: ForgeState) -> Command[Literal[N.EXPLORE.value, N.ACCEPT.value, END]]:  # type: ignore
        """A dropped exploration is logged; the next one starts. A dropped escalation falls back to the
        easy version it was built on, which had passed every check."""
        attempt = state.attempt
        record = {"attempt": attempt.number, "slug": attempt.slug, "reason": attempt.drop_reason, "events": attempt.events}
        if attempt.escalation:
            record["escalation"] = attempt.escalation
        logger.info(f"Dropped attempt {attempt.number}: {attempt.drop_reason}")
        with (Path(state.run_dir) / "dropped.jsonl").open("a") as f:
            f.write(json.dumps(record) + "\n")
        if attempt.fallback is not None:
            self._remember(state, attempt, f"dropped escalation: {attempt.drop_reason[:120]}")
            return self._accept_easy(attempt.fallback, f"the harder version was dropped: {attempt.drop_reason[:200]}")
        explorations = max(state.explorations, attempt.number)
        state.explorations = explorations
        return Command(goto=self._next(state, len(state.accepted)),
                       update={"explorations": explorations, "dropped": [*state.dropped, record]})
