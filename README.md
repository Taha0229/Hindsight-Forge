# Hindsight-Forge

Hindsight Forge turns one pinned commit of a repository (first target: pallets/click) into validated Harbor coding tasks. An explorer agent builds a small feature; the pipeline then writes the task in hindsight from what actually changed, and hardens its tests with oracle, nop, upstream, mutation, red-team and solver checks.

## Setup

Requirements: [uv](https://docs.astral.sh/uv/), Docker, Git, and an Anthropic API key.

```bash
uv sync                                    # Python 3.12, LangGraph, LangChain, deep agents, Harbor 0.25
cp .env.example .env                       # then fill in ANTHROPIC_API_KEY (LANGSMITH_API_KEY is optional)
uv run hindsight-forge check               # calls each model, sends a LangSmith trace, checks Harbor and Docker
```

## Run

One run keeps exploring until `--tasks` tasks are accepted (default 5) or `--max-explorations` is reached (default 12).

```bash
uv run hindsight-forge run                           # 5 tasks from click 8.5.1 (targets/click.toml)
uv run hindsight-forge run --live                    # the same, with a live dashboard of the graph's steps
uv run hindsight-forge run --tasks 1 --skip solver   # quicker; optional checks: mutation, red_team, solver
uv run hindsight-forge run --repo ../click --ref <40-char commit or release tag>   # a local clone at a chosen commit
```

`uv run hindsight-forge harden [tasks...]` sends accepted tasks through the red team again (default: all of the target's). If a shortcut passes the tests, they are fixed and every check reruns.

## Run with Docker

The image holds Python, uv, Git, the Docker CLI and the locked dependencies (Harbor 0.25 included). The pipeline builds task images and runs tests with the host's Docker, so mount the socket, and mount the project at the same path it has on the host: Docker then resolves the folders the pipeline mounts into test containers.

```bash
docker build -t hindsight-forge .
docker run --rm -it --env-file .env -v /var/run/docker.sock:/var/run/docker.sock \
  -v "$PWD":"$PWD" -w "$PWD" hindsight-forge run          # or: check, run --live, dashboard, harden
```

To read a local clone with `--repo`, mount it too (for example `-v /path/to/click:/path/to/click`).

## Outputs

- `tasks/<target>-<slug>/`: accepted Harbor task packages (`instruction.md`, `task.toml`, `environment/`, `solution/`, `tests/` with `fail_to_pass.json` and `pass_to_pass.json`)
- `evidence/<target>-<slug>.json`: how each task was made and validated: facts with their measured results on S₀ and S₁, oracle and nop rewards, upstream check, mutants and which were caught, red-team and solver runs, every retry
- `runs/<run_id>/`: a run's files. Committed: `run.log` (full log), `run.json`, `s0_tests.log` (the existing suite at the base commit), each attempt's Harbor jobs (`attempt-<n>/jobs/`, readable with `harbor view`) and `dropped.jsonl` when an exploration is dropped. Repo copies and caches stay local.

## Dashboard

```bash
uv run hindsight-forge dashboard                     # all tasks: validation matrix, variation, failure cases
uv run hindsight-forge dashboard write-dl-sort       # one task: instruction, facts, checks, timeline
```

## Check the tasks with Harbor

The guide's validation matrix, for any task:

```bash
harbor run -p tasks/click-path-suffixes -a nop    -k 1 -o jobs --no-delete -y   # expect 0.0
harbor run -p tasks/click-path-suffixes -a oracle -k 1 -o jobs --no-delete -y   # expect 1.0
harbor view jobs                                                                # browse the trials
```

Use `uv run harbor` if Harbor 0.25 is not on your PATH. Every accepted task already passed both checks inside the pipeline. To try a real agent: `harbor run -p tasks/<task> -a claude-code -m anthropic/claude-haiku-5-5 --env-file .env -k 1 -o jobs -y`.

## Pipeline

One LangGraph graph (`hindsight_forge/engine.py`), one node per step:

1. **Pin the commit**: release tag (or a given commit) to its 40-character hash; Harbor 0.25.x checked.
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
