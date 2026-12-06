# Hindsight-Forge

Hindsight Forge turns one pinned commit of a repository (first target: pallets/click) into validated Harbor coding tasks. An explorer agent builds a small feature; the pipeline then writes the task in hindsight from what actually changed, and hardens its tests with oracle, nop, upstream, mutation, red-team and solver checks.

## Setup

Requirements: [uv](https://docs.astral.sh/uv/), Docker, and an Anthropic API key.

```bash
uv sync                                    # Python 3.12, LangGraph, LangChain, deep agents, Harbor 0.25
cp .env.example .env                       # then fill in ANTHROPIC_API_KEY (LANGSMITH_API_KEY is optional)
uv run hindsight-forge check               # calls each model, sends a LangSmith trace, checks Harbor and Docker
```

## Run

```bash
uv run hindsight-forge run --target click            # one run: until 5 tasks are accepted (max 12 explorations)
uv run hindsight-forge run --tasks 1 --skip solver   # optional checks: mutation, red_team, solver
```

`uv run hindsight-forge harden [tasks...]` sends accepted tasks through the red team again (default: all of the target's). If a shortcut passes the tests, they are fixed and every check reruns.

Outputs:
- `tasks/<target>-<slug>/`: accepted Harbor task packages (`instruction.md`, `task.toml`, `environment/`, `solution/`, `tests/`)
- `evidence/<target>-<slug>.json`: how each task was made and validated (facts and measured results, oracle and nop rewards, upstream check, mutation score, red-team and solver results, every retry)
- `runs/<run_id>/`: working files and logs of a run; `dropped.jsonl` lists dropped explorations and why

Check a task with Harbor:

```bash
uv run harbor run -p tasks/<task> -a oracle   # 1.0
uv run harbor run -p tasks/<task> -a nop      # 0.0
uv run harbor run -p tasks/<task> -a claude-code -m anthropic/claude-haiku-5-5 --env-file .env   # a real agent
```

## Pipeline

One LangGraph graph (`hindsight_forge/engine.py`), one node per step:

1. **Pin the commit**: release tag to its 40-character hash; Harbor 0.25.x checked.
2. **Build the base image (S₀)**: Docker at `base_commit`, history replaced by one snapshot commit; existing tests must pass offline.
3. **Map the repo**: one summary per source file and a test profile.
4. **Explore**: a deep agent implements one small feature (`src/` only); the existing tests must pass on S₁.
5. **Save the solution**: `src/`-only patch.
6. **Diff and filter**: syntax-tree diff; formatting-only edits are noise.
7. **Goal spec**: atomic facts, each with a probe script and a predicted result.
8. **Diversity gate**: duplicates of accepted tasks are dropped.
9. **Validate the spec**: each probe true on S₁, false on S₀; S₁'s results become the expected values.
10. **Instruction**: from the facts' statements, interfaces and outcomes only.
11. **Tests**: fixed, varied inputs per fact; `fail_to_pass.json`, `pass_to_pass.json`.
12. **Oracle check** (1.0), 13. **Nop check** (0.0), 14. **Upstream check** (tests fail on `main`), 15. **Mutation testing**, 16. **Red team**, 17. **Solver check** (blind Sonnet and Haiku solvers, two runs each; difficulty label = full passes out of four). A test fix from any check loops back through the oracle check.

## Models

Claude through the Anthropic API, called with LangChain's `ChatAnthropic` (`hindsight_forge/llm.py`). Every pipeline step uses Claude Sonnet 5.5 (`claude-sonnet-5-5`; set `HF_DEFAULT_MODEL` to change it). The solver check runs Claude Sonnet 5.5 and Claude Haiku 5.5 (`claude-haiku-5-5`), two runs each.

## Tracing

Runs are traced to LangSmith, in the local environment of the `hindsight-forge` agent (project `hindsight-forge-local`).
