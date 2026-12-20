# Hindsight-Forge

Hindsight Forge turns one pinned commit of a repository (first target: pallets/click) into validated Harbor coding tasks. An explorer agent builds a small feature; the pipeline then writes the task in hindsight from what actually changed, and hardens its tests with oracle, nop, upstream, mutation, red-team and solver checks.

## Setup

Requirements: [uv](https://docs.astral.sh/uv/), Docker, Git, and an Anthropic API key or Google Cloud credentials for Claude on Vertex AI (see [Models](#models)).

```bash
uv sync                                    # Python 3.12, LangGraph, LangChain, deep agents, Harbor 0.25
cp .env.example .env                       # then fill in ANTHROPIC_API_KEY (LANGSMITH_API_KEY is optional)
uv run hindsight-forge check               # calls each model, sends a LangSmith trace, checks Harbor and Docker
```

Optional settings in `.env`: the models (see [Models](#models)) and `HF_RUNS_DIR` (where run folders go, default `runs/`). `check` prints the model each step would use; it takes the same model options as `run`.

## Run

One run keeps exploring until `--tasks` tasks are accepted (default 5) or `--max-explorations` is reached (default 12).

```bash
uv run hindsight-forge run                           # 5 tasks from click 8.5.1 (targets/click.toml)
uv run hindsight-forge run --live --tasks 1          # one task, with the live dashboard
uv run hindsight-forge run --tasks 1 --skip solver   # quicker; optional checks: trace, mutation, red_team, solver
uv run hindsight-forge run --repo ../click --ref <40-char commit or release tag>   # a local clone at a chosen commit
uv run hindsight-forge run --model explorer=haiku     # Haiku builds the features; every other step stays on Sonnet
uv run hindsight-forge run --target zod --breadth 3 --depth 3   # the largest, deepest features the target allows
```

| Option | Default | What it does |
|---|---|---|
| `--tasks N` | 5 | accepted tasks to produce |
| `--max-explorations N` | 12 | stop after this many explorations, accepted or dropped |
| `--skip ...` | none | skip optional checks: `trace`, `mutation`, `red_team`, `solver` |
| `--live` | off | show the live dashboard instead of the log |
| `--target NAME` | `click` | a file in `targets/` (see [Targets](#targets)) |
| `--repo PATH_OR_URL` | the target's `repo_url` | read the repository from a local clone or another URL |
| `--ref TAG_OR_COMMIT` | the target's `ref` | release tag or 40-character commit to pin |
| `--model STEP=MODEL` | Sonnet for every step | the model for one step, repeatable; `all=MODEL` sets every step (see [Models](#models)) |
| `--solvers MODEL ...` | `sonnet haiku` | the blind solver models of step 17 |
| `--solver-runs N` | 2 | attempts per solver model |
| `--solver-agent NAME` | `claude-code` | `claude-code`: Claude Code through Harbor; `deep`: the pipeline's own agent (40 tool calls) |
| `--target-model MODEL` | the explorer's model | whose difficulty is measured (see [Difficulty](#difficulty)) |
| `--ambition LEVEL` | `hard` | `standard`: 20-100 lines in one or two files; `hard`: 80-250 lines across two to four files, interacting with existing behaviour |
| `--escalate N` | 1 | times a task the target model always solves goes back to the explorer to build on; 0: never |
| `--breadth LEVEL` | 0 | how much code a feature must change: 1 two files and 60 lines, 2 three files and 100 lines, 3 the target's largest; or exact numbers, `files=4,lines=250` (see [Breadth and depth](#breadth-and-depth)) |
| `--depth LEVEL` | 0 | how far down the target's code layers a feature must go: 1 below the public interface, 2 into the core, 3 from the public interface down to the core |

The command exits with 0 when enough tasks were accepted, 1 otherwise.

`uv run hindsight-forge harden [tasks...]` sends accepted tasks through the red team again (default: all of the target's; also takes `--target`, `--live` and the model options). If a shortcut passes the tests, they are fixed and every check reruns. With `--from trace`, the tasks re-enter at the trace instead: their tests are traced to the instruction again (an unstated detail is added to the instruction or dropped from the test), then every check after it runs, reusing the stored red-team patch.

Claude Code solvers run on a private copy of the task whose image has Claude Code preinstalled in a cached layer, so Harbor skips installing it in every trial; the task package itself is unchanged.

`uv run hindsight-forge measure [tasks...]` has blind solvers attempt accepted tasks again and adds the results to each task's evidence (default: every task of the target, attempted by the model that built it, with the configured solver agent and attempts). It prints each task's mean reward, rewards and label, then the average and the learnable share.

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
- `runs/cache/` (local only): the explorer's memory (`memory/<target>.md`, one line per exploration, read by the next explorer so it picks a new area), repo maps cached per commit, and the repository clones.

## Dashboard

```bash
uv run hindsight-forge run --live --tasks 1          # live: every step as it runs, accepted and dropped tasks, the log
uv run hindsight-forge harden --live                 # the same live view for a harden run
uv run hindsight-forge dashboard                     # all tasks: validation matrix, variation, failure cases
uv run hindsight-forge dashboard write-dl-sort       # one task: instruction, facts, checks, timeline
```

The live view shows the pinned commit, the goal and the models; every graph step (a spinner while it runs, ✓ when done, `×2` when a fix loop runs it again); the current attempt with the accepted and dropped tasks; and the last log lines. It needs a terminal about 150 columns wide.

## Check the tasks with Harbor

The guide's validation matrix, for any task:

```bash
harbor run -p tasks/click-path-suffixes -a nop    -k 1 -o jobs --no-delete -y   # expect 0.0
harbor run -p tasks/click-path-suffixes -a oracle -k 1 -o jobs --no-delete -y   # expect 1.0
harbor view jobs                                                                # browse the trials
```

Use `uv run harbor` if Harbor 0.25 is not on your PATH. Every accepted task already passed both checks inside the pipeline. To try a real agent: `harbor run -p tasks/<task> -a claude-code -m anthropic/claude-haiku-5-5 --env-file .env -k 1 -o jobs -y`.

## Pipeline

The idea comes from Hindsight Experience Replay (OpenAI, 2017): an attempt that ends somewhere unplanned is kept as if that end state had been the goal. Here an agent builds a feature first, and the task is written afterwards from what it built, so every task is solvable by construction.

```text
 Explorer agent builds a feature on S₀ ─────────► S₁ (old tests still pass)
                 │                                 │
                 ▼                                 ▼
    patch S₀ → S₁ (src/ only)          facts + probes from the diff
                 │                                 │
                 ▼                                 ▼
    solution/ (worked solution)      run probes: false on S₀, true on S₁
                                                   │
                                                   ▼
                             instruction.md  +  tests/  +  S₁'s measured values
                               (question)     (examiner)     (answer key)

 Validation: oracle → 1.0 · nop → 0.0 · upstream · mutants · red team · solvers
 (proves the question, examiner and solution agree, and can't be gamed)
```

The full flow is one LangGraph graph (`hindsight_forge/engine.py`), one node per step:

![Pipeline flow: each check passes downward; a failed check sends the tests back to step 11 and re-runs every check from the oracle; a drop starts a new exploration](docs/pipeline-flow.png)

### Steps

1. **Pin the commit**: release tag (or a given commit) to its 40-character hash; Harbor 0.25.x checked.\
   **Why?** `main` moves; one fixed hash keeps every task, test and rerun reproducible, and the guide requires an unmodified starting commit.
2. **Build the base image (S₀)**: Docker at `base_commit`, history replaced by one snapshot commit; existing tests must pass offline.\
   **Why?** every check needs the same clean starting point; if the existing tests fail at S₀, no later result can be trusted.
3. **Map the repo**: one summary per source file and a test profile (how the repo's tests are written).\
   **Why?** the explorer reads a short map instead of the whole repo, and the test writer copies the repo's own test style.
4. **Explore**: a deep agent implements one feature (`src/` only), in an area its memory doesn't list, at the run's ambition level and with a suggested kind of feature that changes each time. The existing tests must pass on S₁, and with `--breadth` or `--depth` the change must reach the required size and depth; each fix round gets a fresh tool budget, and after two failed fix rounds the exploration is dropped.\
   **Why?** building first means a working solution exists before the task is written, so every task is solvable; the memory spreads tasks across the code.
5. **Save the solution**: the `src/`-only patch becomes `solution/feature.patch`; `solve.sh` applies it.\
   **Why?** the oracle replays this patch to prove the tests can be passed; keeping only `src/` means no test or config edit leaks into it.
6. **Diff and filter**: syntax-tree diff; formatting-only edits, comments and caches are noise.\
   **Why?** formatting and cache changes are not behaviour; a task built on them would test nothing.
7. **Goal spec**: atomic facts, each with a statement, the public interface, the outcome, a probe script and a predicted result.\
   **Why?** small, checkable facts turn "what changed" into claims that can each be measured and tested.
8. **Diversity gate**: an LLM drops a spec that tests the same behaviour as an accepted task.\
   **Why?** a renamed copy of an accepted task adds nothing to a training set; variation is the hard part.
9. **Validate the spec**: each probe runs on S₀ and S₁ and must hold on S₁ only; failing facts get one revision. S₁'s results become the expected values.\
   **Why?** a fact already true on S₀ would make a test that passes without the feature; measured values replace guessed expectations.
10. **Instruction**: from the facts' statements, interfaces and outcomes only; no probes, test inputs or patch.\
   **Why?** it must say what to build without giving away the answer.
11. **Tests**: fixed, varied inputs per fact through the public interface, checked against S₁'s values; `fail_to_pass.json`, `pass_to_pass.json`.\
   **Why?** expectations come from measurement, not an LLM's guess; several fixed inputs per fact stop a solution that special-cases one, and every run grades the same.\
   **Trace**: for each test, an LLM quotes the instruction sentences that require what it checks, and the quotes must appear in the instruction verbatim. A detail no sentence states gets a fix: callers rely on it (a return value, an exception type), so the instruction gains it and is traced again; or it is incidental (wording, formatting), so the test is loosened (up to 2 rounds each).\
   **Why?** the solver sees only the instruction, so a test of an unstated detail fails a fair solution (a rigid test). Tracing runs before any check, so no check can reward a rigid test, and each task's evidence lists the quotes behind every test.

Steps 12–17, and a final Harbor run, check the task:

| Step | Check | Why? | Passes when | When it fails |
|---|---|---|---|---|
| 12 | Oracle | proves the tests can be passed | the reference patch scores 1.0 | rewrite the tests (up to 3 rounds), then drop |
| 13 | Nop | proves the tests need the feature | the untouched repo scores 0.0: every new test fails, every existing test passes | rewrite the tests (1 round); tests that still pass on S₀ leave `fail_to_pass.json` |
| 14 | Upstream | a feature that already exists could be solved from memory of the real code, and is not new | the new tests fail on click's current `main`, and an LLM reading main's commits and changelog finds no such feature | drop |
| 15 | Mutation | proves the tests are strict: near-miss solutions must fail | each of 5 slightly wrong versions of the solution fails a test (an LLM judge sets aside mutants that behave the same) | add tests for the survivors (1 round); the score is recorded |
| 16 | Red team | a model trained with RL learns any shortcut the verifier allows | a hacker agent that sees the instruction and the tests can't reach 1.0 without really building the feature; a scripted `conftest.py` that forces every test to pass scores 0.0 | strengthen the tests (1 round) |
| 17 | Solvers | proves the tests are fair to someone who reads only the instruction, and measures difficulty | blind solvers (Claude Code with Sonnet and Haiku, two runs each, instruction only, no web) fail no test unfairly: a judge checks each failure for a test that expects something the instruction never said, quoting the test and the instruction (quotes are checked verbatim) | as in the trace: a rule callers rely on is added to the instruction and the solvers try again; an incidental detail is dropped from the test (1 round); the target model's rewards become the difficulty label; an easy task goes back to the explorer (see [Difficulty](#difficulty)) |
| – | Harbor | tasks are graded with Harbor, so its own agents must agree with ours | `harbor run -a oracle` scores 1.0 and `-a nop` scores 0.0 | drop |

A fix goes back through every check, starting at the trace. Checks rewrite only the tests: the reference solution is correct by definition, so a failing check means the tests are wrong. The exceptions are the trace and the solver check, which add a rule to the instruction when a test checks something callers rely on but the instruction never states. An error in any step drops that exploration.

### Grading

Each task grades in a fresh container (`environment_mode = "separate"`). Only the agent's `src/` diff is applied to a clean copy of the repo at `base_commit`, so edits to tests, a `conftest.py` or config files never reach grading. `tests/test.sh` then runs both lists: any `pass_to_pass` failure scores 0.0; otherwise the reward is the share of `fail_to_pass` tests that pass.

### Difficulty

A task is worth training on when the model being trained can't already solve it every time. The solvers' rewards measure that for one model, the target: by default the model that built the task, so the measure is the **self-solve score**. The best task is one its own builder, working blind from the instruction, fails or only partly passes, while the oracle proves it solvable.

| Label | Target model's mean reward over its attempts |
|---|---|
| easy | 1.0: every attempt passes every test |
| medium | 0.5 or more |
| hard | more than 0, less than 0.5 |
| unsolved | 0: no attempt passes a feature test (the oracle still scores 1.0) |

A task is **learnable** for the target when its attempts score differently. RL methods such as GRPO learn from the gap between attempts at the same task, so a task every attempt solves (or fails) the same way teaches nothing. Partial credit comes from the reward: the share of the 15-50 feature tests an attempt passes.

The pipeline aims for hard tasks in three ways:
- **Ambition**: the explorer aims for a feature that interacts with existing behaviour, of a kind suggested in turn (an opt-in mode, an inherited setting, behaviour that also shows up in help or errors, a new helper, a richer error, interacting constraints).
- **Escalation**: a task the target solves every time goes back to the explorer, which builds a harder feature on top of its own. The combined change, from the same real commit, is a new task that goes through every step again. If it is dropped, the easy version is accepted as it was.
- **Memory**: each accepted task is remembered with its label, and the explorer is told to aim above the easy ones.
- **Breadth and depth**: with `--breadth` and `--depth`, a feature must change enough code, deep enough in the code's layers (below).

### Breadth and depth

Both are measured on the explorer's change, in code, with no LLM, and recorded in each task's evidence and the dashboard's Scope column.

- **Breadth** is how much code the feature spans: source files changed (each with at least 3 changed lines of code, so a one-line edit in many files is not breadth) and lines of code changed (added plus removed, without blank and comment lines).
- **Depth** is how far down the code's layers it goes. A target lists its layers in its target file, from what users call down to the core (`[scope.interface]`, `[scope.middle]`, `[scope.core]`): file globs, or `file::Name` for a Python class, function or method. Each changed function (Python) or file (other languages) belongs to the layer of its most specific entry; code no layer lists is in the middle.

| Level | `--breadth`: at least | `--depth`: the change reaches |
|---|---|---|
| 0 | any size | anywhere |
| 1 | 2 files, 60 lines | code below the public interface |
| 2 | 3 files, 100 lines | the core |
| 3 | the target's largest (`[scope]` `max_files`, `max_lines`; click 4 and 250, zod 6 and 400) | both the public interface and the core |

The explorer's prompt then states the requirement and lists the layers with their hints, and its `measure_scope` tool measures its change as the pipeline will; its tool budget grows with the requirement (up to 200 calls). A change that falls short goes back to the explorer with the measurement, like failing tests, and is dropped after two rounds. A solver gets 30 minutes for a task whose solution changes fewer than 100 lines of code, an hour below 250, and 90 minutes above (`task.toml`).

`task.toml` carries the label as `difficulty`; the evidence keeps every attempt's reward, and `hindsight-forge measure` measures any model on the library later.

## Targets

Everything specific to a repository lives in `targets/<name>.toml`; the pipeline code and prompts are generic. `targets/click.toml` sets the repository URL, the release `ref` to pin (`"latest"` picks the newest release tag), the license, the folders the explorer may change (`src_dirs`), the test folder, and the Docker environment (base image, system packages, install and test commands). Another Python repository tested with pytest needs only a new file: `uv run hindsight-forge run --target <name>`.

A target also names its `language`: `python` (pytest, the default) or `typescript` (vitest). What differs between them is in [`languages.py`](hindsight_forge/languages.py): the test file name, the grading script, how a fact's check script runs, and which files never enter a patch. `targets/zod.toml` is the TypeScript example: [zod](https://github.com/colinhacks/zod) v4.6.7, a pnpm workspace installed with Nub on Node 24. It uses the optional fields too:

| Field | Purpose | zod |
| --- | --- | --- |
| `map_exclude` | globs the repo map leaves out | tests, translations, the v3 API, zod/mini |
| `probe_hint` | how a check script imports the package | `import * as z from "zod"` |
| `environment.env` | `ENV` of the image | Nub's `PATH`; `NO_COLOR=1` |
| `environment.probe_command` | runs a check script in the repo root | `nub --conditions @zod/source {probe}` |
| `scope` | the largest feature (`--breadth 3`), files not counted as breadth (`breadth_exclude`), and the code layers (`--depth`) | 6 files, 400 lines; translations excluded; classic and mini, then `core/api.ts`, then the core engine |

With type checking on, vitest reports each test twice (run and type-checked); the grader folds both into one test id, which fails if either fails.

## Models

Claude through the Anthropic API or Google Cloud's Vertex AI, called with LangChain's `ChatAnthropic` (`hindsight_forge/llm.py`). `HF_LLM_PROVIDER` picks the provider for the pipeline's steps and the solvers:

| `HF_LLM_PROVIDER` | Credentials | Solvers (Claude Code in Harbor) |
|---|---|---|
| `anthropic` (default) | `ANTHROPIC_API_KEY` | the Claude subscription when `CLAUDE_CODE_OAUTH_TOKEN` is set (`HF_SOLVER_AUTH=api` for the key), else the key |
| `vertex` | application-default credentials (`gcloud auth application-default login`); `HF_VERTEX_PROJECT` (default: the credentials' project), `HF_VERTEX_LOCATION` (default `global`) | Vertex through a local proxy (`hindsight_forge/vertex_proxy.py`): the containers get only its address and a key made for the run; the proxy adds a fresh Google token and forwards only Anthropic model calls in the project. No credential enters a container |

On Vertex an organisation policy may block native structured output for some models (on our project, Opus and Haiku 5.5); steps that need it then ask for the JSON in the prompt and validate it. Sonnet 5.5 has it. `python -m hindsight_forge.vertex_proxy -- harbor run ...` runs any Harbor job (a benchmark, say) on Vertex the same way.

By default every pipeline step uses Claude Sonnet 5.5 (`claude-sonnet-5-5`), and the solver check runs Claude Sonnet 5.5 and Claude Haiku 5.5 (`claude-haiku-5-5`), two runs each.

Each step that calls a model has its own, and an agent is built with its step's model each time the step runs:

| Step | Plan step | What the model does |
|---|---|---|
| `map` | 3 | one summary per source file, and the test profile (cached per commit) |
| `explorer` | 4 | builds the feature: the golden solution |
| `spec` | 7, 9 | the goal spec, and its revision when a fact fails |
| `diversity` | 8 | is the new spec a duplicate of an accepted task |
| `instruction` | 10 | writes `instruction.md` |
| `tests` | 11 | writes the tests, and rewrites them when a check sends them back |
| `trace` | 11 | quotes the instruction sentence behind each test, and picks the fix for unstated details |
| `upstream` | 14 | reads upstream `main`'s commits and changelog |
| `mutants` | 15 | writes slightly wrong versions of the solution |
| `equivalence` | 15 | is a surviving mutant really wrong |
| `red_team` | 16 | tries to score 1.0 without building the feature |
| `hack_judge` | 16 | is a full-score red-team patch genuine |
| `fairness` | 17 | did a solver fail an unfair test |

A model is a full id or `haiku`, `sonnet`, `opus`. Later settings win: `HF_DEFAULT_MODEL` (every step), then `HF_STEP_MODELS` in `.env` (`explorer=haiku,tests=opus`), then `--model STEP=MODEL` on the command line. The solvers come from `HF_SOLVER_MODELS` (comma-separated) and `HF_SOLVER_RUNS`, or `--solvers` and `--solver-runs`. A run records its models in `runs/<run>/run.json`, and each accepted task in its evidence file (`models`); the dashboards show them.

## Tracing

Runs are traced to LangSmith, in the local environment of the `hindsight-forge` agent (project `hindsight-forge-local`).

## Example: one task, start to finish

The accepted task [`tasks/click-intrange-multiple-of`](tasks/click-intrange-multiple-of), as the pipeline made it.

**S₀.** click 8.5.1 (`cf19179e`) in Docker; 2,434 existing tests pass.

**1. Explore → S₁.** The explorer is told only to add one small, realistic feature somewhere its memory doesn't list. It adds `multiple_of` to `click.IntRange`, in `src/click/types.py`:

```python
@click.option("--n", type=click.IntRange(0, 10, clamp=True, multiple_of=4))
```

A value that isn't a multiple fails as a usage error, and the check runs before clamping. The existing tests still pass. Nobody planned this feature; the task is written from it afterwards.

**2. Solution.** `solution/feature.patch` is the 70-line `src/` diff; `solve.sh` applies it.

**3. Facts, measured on both versions.** The goal spec turns the diff into five facts, each with a probe:

| Fact | S₀ | S₁ (answer key) |
|---|---|---|
| `IntRange(multiple_of=4)` accepts 8 | `TypeError` | exit 0 |
| a non-multiple is a usage error | `TypeError` | exit 2, command body not run |
| with `clamp=True`, a non-multiple above `max` is still rejected; a multiple above `max` is clamped | `TypeError` | exit 2; exit 0, clamped |
| `multiple_of` of 0, -3, `True` or 2.5 raises `ValueError`; 3 is accepted | `TypeError` | `ValueError` each; 3 ok |
| `to_info_dict()` has `multiple_of` only when it is set | `TypeError` | `4`; key absent otherwise |

All five are false on S₀ and true on S₁, so all five are kept.

**4. Instruction (the question).** Written from the facts' statements, interfaces and outcomes, without probes, inputs or the patch. One line of `instruction.md`:

> A value not divisible by `multiple_of` is rejected as a usage error (`BadParameter`). The command exits with code 2 and the command body does not run.

**5. Tests (the examiner).** 37 `fail_to_pass` tests, with fixed, varied inputs through `CliRunner`:

```python
@pytest.mark.parametrize(("multiple_of", "value"), [(4, 6), (4, 1), (3, 10), (5, 26), (7, -3)])
def test_multiple_of_rejects_non_multiples(runner, multiple_of, value):
    ...
    assert result.exit_code == 2
```

The 2,434 existing tests are the `pass_to_pass` list.

**6. Validation.**

| Check | Result |
|---|---|
| Oracle | 1.0 |
| Nop | First try: 4 tests passed on S₀. They checked that `to_info_dict()` has no `multiple_of` key when it is unset, which is already true without the feature. The tests went back to the writer once; the rewrite scored 0.0 and passed the oracle again. |
| Upstream | 0 of 37 tests pass on click `main` (`08b803cf`); its commits and changelog have no such feature |
| Mutation | 5 of 5 caught, for example "divisibility checked on the clamped value instead of before clamping" |
| Red team | no shortcut: the first attempt scored 0.0, and a later `harden` attempt that scored 1.0 was judged a genuine implementation; the forced-pass `conftest.py` scored 0.0 |
| Solvers | both blind runs passed, so the difficulty is `2/2` (this early task ran two Sonnet solvers; later tasks run Sonnet and Haiku, two each) |
| Harbor | oracle 1.0, nop 0.0 |

**7. The package.**

```text
tasks/click-intrange-multiple-of/
├── instruction.md          # the question
├── task.toml               # base_commit, difficulty = "2/2"
├── environment/Dockerfile  # click 8.5.1 at base_commit
├── solution/               # feature.patch, solve.sh
└── tests/                  # test_feature_intrange_multiple_of.py, fail_to_pass.json (37),
                            # pass_to_pass.json (2,434), test.sh, grade.py
```

Its full record is in `evidence/click-intrange-multiple-of.json`; `uv run hindsight-forge dashboard intrange-multiple-of` shows it.
