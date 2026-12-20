# Running Hindsight Forge locally

The commands to start the pipeline, watch it live, look at what earlier runs built, and inspect one task. Run them from the `Hindsight-Forge` folder. The [README](../README.md) explains every option in full.

## 1. Set up (once)

```bash
uv sync                          # Python 3.12 and the locked dependencies, Harbor 0.25 included
cp .env.example .env             # add ANTHROPIC_API_KEY (LANGSMITH_API_KEY and CLAUDE_CODE_OAUTH_TOKEN are optional)
uv run hindsight-forge check     # calls each model, checks Harbor and Docker, prints the model of every step
```

Docker must be running. The first run on a target builds its base image. That takes a few minutes for click; zod's image is larger and takes longer.

## 2. Start a run

Each run prints its id at the start (for example `click-20261220-093012`). Its files go to `runs/<run_id>/`. An accepted task goes to `tasks/<name>/`, with its record in `evidence/<name>.json`.

| What | Command | About |
|---|---|---|
| One click task, every check, live view | `uv run hindsight-forge run --live --tasks 1` | 15-30 min, and as much again if the task is easy and escalates |
| The same without escalation | `uv run hindsight-forge run --live --tasks 1 --escalate 0` | 15-30 min |
| Quicker: no blind solvers | `uv run hindsight-forge run --live --tasks 1 --escalate 0 --skip solver` | about 10 min |
| Quickest: oracle, nop, upstream and Harbor only | `uv run hindsight-forge run --live --tasks 1 --skip trace mutation red_team solver` | a few minutes after setup |
| One zod (TypeScript) task | `uv run hindsight-forge run --target zod --live --tasks 1` | about 40 min |
| The largest, deepest feature zod allows | `uv run hindsight-forge run --target zod --breadth 3 --depth 3 --escalate 0 --live --tasks 1` | 40 min to a few hours |
| Opus as the explorer | `uv run hindsight-forge run --model explorer=opus --live --tasks 1` | |
| Haiku for every step | `uv run hindsight-forge run --model all=haiku --live --tasks 1` | |
| Measure difficulty for another model | `uv run hindsight-forge run --target-model haiku --live --tasks 1` | |

More options:
- **Solvers:** `--solvers sonnet haiku` and `--solver-runs 2` set who attempts each task and how often. `--solver-agent deep` swaps Claude Code for the pipeline's own agent.
- **Size and depth:** `--ambition standard|hard` sets how big a feature the explorer aims for (`hard` is the default). `--breadth 0-3` or `--breadth files=4,lines=250` sets the change size it must reach, and `--depth 0-3` how far down the code's layers.
- **Run length:** `--tasks N` sets how many tasks to accept, and `--max-explorations N` caps the attempts (default 12).

The command exits 0 when enough tasks were accepted and 1 otherwise.

Run one pipeline at a time. With Claude Code solvers on one Claude subscription, parallel runs hit its usage limit. Attempts cut off that way are now left out of the results.

### With Docker instead of uv

```bash
docker build -t hindsight-forge .
docker run --rm -it --env-file .env -v /var/run/docker.sock:/var/run/docker.sock \
  -v "$PWD":"$PWD" -w "$PWD" hindsight-forge run --live --tasks 1
```

Any command on this page works the same way: replace `uv run hindsight-forge` with the `docker run …` prefix above.

## 3. Watch a run live

- **Live dashboard:** add `--live` to `run` or `harden`. It shows every graph step (spinner while running, ✓ when done, `×2` when a fix loop ran it again), the current attempt, the accepted and dropped tasks, and the last log lines. It needs a terminal about 150 columns wide, so maximise the window or make the font smaller.
- **Plain log:** without `--live` the log prints to the terminal. From a second terminal, follow the newest run:

  ```bash
  ls -td runs/*/ | head -3                 # the newest run folders
  tail -f runs/<run_id>/run.log
  ```

- **LangSmith:** with `LANGSMITH_API_KEY` set, each run is one trace named `forge <run_id>` in the project `hindsight-forge-local`.

## 4. See what earlier runs built

**In the terminal:**

```bash
uv run hindsight-forge dashboard
```

This overview shows:
- headline tiles: tasks, feature and regression tests, mutants caught, the Harbor matrix, and the self-solve score;
- the validation matrix: one row per task, with its scope (files, lines, depth), oracle, nop, upstream, mutants, red team, each solver model and the target model's result;
- the variation across files, and every failure the pipeline caught.

It also needs about 150 columns.

**In the browser.** The local copy of the site reads `tasks/`, `evidence/` and `runs/` from the folder that `PIPELINE_DIR` in `Hindsight-Forge-Web/.env.local` names. Point it at this folder to see the current library; a task accepted a minute ago then appears after a page reload. From the `Hindsight-Forge-Web` folder:

```bash
docker compose -f docker-compose.yml -f compose.local.yml --env-file .env.local up -d --build
```

| Address | What |
|---|---|
| http://localhost:8080 | the site: Task library, Task inspector, Forge (starts a run) |
| http://localhost:8081 | Harbor's viewer, task packages |
| http://localhost:8082 | Harbor's viewer, oracle and nop trials |

The site uses the pipeline's Docker image, so after changing the pipeline code, rebuild it (`docker build -t hindsight-forge .` in `Hindsight-Forge`) and run the compose command again.

**A past run's own files:**

```bash
ls runs/                                                       # every run, by target and start time
less runs/<run_id>/run.log                                     # the full log
cat runs/<run_id>/dropped.jsonl                                # explorations it dropped, and why
uv run harbor view runs/<run_id>/attempt-1/jobs --jobs -p 8090 # its Harbor trials in the browser
```

## 5. One task

Use the full task name, as listed by `ls tasks` (for example `click-write-dl-sort` or `zod-deep-unknown-keys-policy`).

```bash
uv run hindsight-forge dashboard click-write-dl-sort
```

This prints:
- the instruction, which is all the solver sees;
- the facts, each with its result before the feature (S₀) and after it (S₁);
- the scope: files, lines and code layers;
- Harbor and upstream results;
- the red team, the mutants and the blind solvers with their rewards;
- the timeline, including every repair.

The files behind it:

```bash
cat tasks/click-write-dl-sort/instruction.md        # the task as the solver reads it
ls tasks/click-write-dl-sort/tests                   # test file, fail_to_pass.json, pass_to_pass.json, test.sh
less evidence/click-write-dl-sort.json               # how it was made and validated
```

Check it again with Harbor:

```bash
uv run harbor run -p tasks/click-write-dl-sort -a oracle -k 1 -o jobs --no-delete -y   # expect 1.0
uv run harbor run -p tasks/click-write-dl-sort -a nop    -k 1 -o jobs --no-delete -y   # expect 0.0
uv run harbor view jobs --jobs -p 8090                                                  # the trials
uv run harbor view tasks --tasks -p 8091                                                # every task package
```

Have Claude Code attempt it, blind, as the pipeline's solvers do:

```bash
uv run harbor run -p tasks/click-write-dl-sort -a claude-code -m anthropic/claude-haiku-5-5 \
  --env-file .env -k 1 -o jobs -y
```

Measure a model on it, or send it through the checks again:

```bash
uv run hindsight-forge measure --target zod zod-object-key-count --target-model sonnet   # results join its evidence
uv run hindsight-forge harden --target zod zod-object-key-count --live                  # red team and every check after it
uv run hindsight-forge harden --target zod zod-object-key-count --from trace --live     # from the trace onward
```

## 6. Before a demo

1. Start Docker, then run `uv run hindsight-forge check`.
2. About an hour before you present, start one task in a wide terminal: `uv run hindsight-forge run --live --tasks 1 --escalate 0`.
3. When the log says `Accepted <name>`, open it with `uv run hindsight-forge dashboard <name>`. For the whole library, run `uv run hindsight-forge dashboard` or reload http://localhost:8080.
4. Don't start a second run while the first is going.
5. Keep a finished task ready in case the run is not done in time: `uv run hindsight-forge dashboard zod-deep-unknown-keys-policy` (9 files, 401 lines, depth 3).
