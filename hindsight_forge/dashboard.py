"""Terminal dashboard (Rich).

- `hindsight-forge dashboard [task]`: the accepted tasks and how each was validated, read from
  tasks/, evidence/ and runs/.
- `hindsight-forge run --live`: the graph's steps as they run, from LangGraph's task stream.
"""

import json
import logging
import time
from collections import Counter, deque
from datetime import datetime
from importlib.metadata import version

from rich import box
from rich.console import Console, Group
from rich.live import Live
from rich.markdown import Markdown
from rich.padding import Padding
from rich.panel import Panel
from rich.spinner import Spinner
from rich.table import Table
from rich.text import Text

from hindsight_forge.analysis import changed_files
from hindsight_forge.config import (
    BASE_DIR,
    DEFAULT_MODEL,
    RUNS_DIR,
    SOLVER_MODELS,
    SOLVER_RUNS,
    step_models,
)
from hindsight_forge.difficulty import target_summary
from hindsight_forge.enums import ForgeNodes as N

TASKS_DIR, EVIDENCE_DIR = BASE_DIR / "tasks", BASE_DIR / "evidence"

BRAND, ACCENT, DIM = "bold magenta", "cyan", "grey58"
GOOD, BAD, WARN = "green", "red", "yellow"

STEPS = [  # graph node, plan step, label
    (N.PIN_COMMIT, "1", "Pin the commit"),
    (N.BUILD_BASE_IMAGE, "2", "Build the base image (S₀)"),
    (N.MAP_REPO, "3", "Map the repo"),
    (N.LOAD_TASK, "·", "Load an accepted task (harden)"),
    (N.EXPLORE, "4", "Explore: build a feature"),
    (N.SAVE_SOLUTION, "5", "Save the solution"),
    (N.DIFF_AND_FILTER, "6", "Diff and filter"),
    (N.BUILD_GOAL_SPEC, "7", "Goal spec: facts and probes"),
    (N.DIVERSITY_GATE, "8", "Diversity gate"),
    (N.VALIDATE_SPEC, "9", "Validate the spec on S₀ and S₁"),
    (N.WRITE_INSTRUCTION, "10", "Write the instruction"),
    (N.WRITE_TESTS, "11", "Write the tests"),
    (N.TRACE_TESTS, "↳", "Trace each test to the instruction"),
    (N.ORACLE_CHECK, "12", "Oracle check"),
    (N.NOP_CHECK, "13", "Nop check"),
    (N.UPSTREAM_CHECK, "14", "Upstream check"),
    (N.MUTATION_TESTING, "15", "Mutation testing"),
    (N.RED_TEAM, "16", "Red team"),
    (N.SOLVER_CHECK, "17", "Solver check"),
    (N.ESCALATE, "↺", "Escalate: build on an easy feature"),
    (N.ACCEPT, "✓", "Accept: Harbor oracle and nop"),
    (N.DROP, "✗", "Drop"),
]
SETUP = {N.PIN_COMMIT.value, N.BUILD_BASE_IMAGE.value, N.MAP_REPO.value}
FAILURE_MARKERS = ("sent back", "F2P pass on S₀", "failing fact", "unfair", "shortcut found=True",
                   "instruction now states")


def short_model(model: str) -> str:
    return model.removeprefix("claude-").split("-")[0].capitalize()


def describe_models(models: dict[str, str]) -> str:
    """'Sonnet' when every step uses one model, else the usual one and the exceptions: 'Sonnet · explorer Haiku'."""
    if not models:
        return "–"
    usual = Counter(models.values()).most_common(1)[0][0]
    others = [f"{step} {short_model(model)}" for step, model in models.items() if model != usual]
    return " · ".join([short_model(usual), *others])


def task_models(task: dict) -> dict[str, str]:
    """The model of each pipeline step that made the task (one model for tasks made before per-step models)."""
    return task.get("models") or {"all": task.get("model", DEFAULT_MODEL)}


def task_target(task: dict) -> dict:
    """How the target model did: the latest `measure` run, else the pipeline's solvers (for tasks made
    before targets, the model that built the task is the target)."""
    for record in reversed(task.get("measurements") or []):
        if record.get("target"):
            return {**record["target"], "agent": record.get("agent", "")}
    if task["solver"].get("target"):
        return {**task["solver"]["target"], "agent": task["solver"].get("agent", "deep")}
    explorer = task_models(task).get("explorer") or task.get("model", DEFAULT_MODEL)
    summary = target_summary(task["solver"].get("runs", []), explorer, explorer)
    return {**summary, "agent": "deep"} if summary else {}


def target_cell(goal: dict) -> Text:
    if not goal:
        return Text("–", style=DIM)
    style = {"easy": WARN, "medium": GOOD, "hard": GOOD, "unsolved": ACCENT}.get(goal["label"], DIM)
    return Text.assemble((f"{goal['mean']:.2f}", f"bold {style}"), (f"\n{goal['label']}", style))


def solver_columns(tasks: list[dict]) -> list[str]:
    """Every solver model in the tasks' runs, in order of first use; the configured ones when there are none."""
    used = [r.get("model", DEFAULT_MODEL) for t in tasks for r in t["solver"].get("runs", [])]
    return list(dict.fromkeys(used)) or list(SOLVER_MODELS)


def scope_cell(scope: dict | None) -> Text:
    """Breadth and depth: files, lines of code, and the depth reached (scope.measure)."""
    if not scope:
        return Text("–", style=DIM)
    return Text.assemble((f"{scope['files']}f {scope['lines']}l", ""), (f"\nd{scope['depth']}", DIM))


def clip(text: str, limit: int) -> str:
    text = " ".join(str(text).split())
    return text if len(text) <= limit else text[:limit].rsplit(" ", 1)[0] + " …"


def mark(ok: bool, good: str = "✓", bad: str = "✗") -> Text:
    return Text(good if ok else bad, style=GOOD if ok else BAD)


def ratio(text: str) -> Text:
    """'5/5' in green, '3/5' in yellow, '0/5' in red."""
    try:
        done, total = (int(x) for x in text.split("/"))
    except ValueError:
        return Text(text or "–", style=DIM)
    return Text(text, style=GOOD if done == total else WARN if done else BAD)


def brand_bar(subtitle: str) -> Table:
    grid = Table.grid(expand=True)
    grid.add_column()
    grid.add_column(justify="right")
    grid.add_row(Text.assemble(("◆ HINDSIGHT FORGE", BRAND), ("   coding task factory", DIM)), Text(subtitle, style=DIM))
    return grid


def key_values(*pairs: tuple[str, str]) -> Text:
    text = Text()
    for i, (key, value) in enumerate(pairs):
        text.append(("   " if i else "") + key + " ", style=DIM)
        text.append(value, style="bold")
    return text


## Data


def repos(tasks: list[dict]) -> list[dict]:
    """Each repository release in the library, in order of first appearance, with its baseline tests."""
    seen: dict[str, dict] = {}
    for t in tasks:
        seen.setdefault(f"{t['target']}:{t['base_commit']}", {
            "target": t["target"], "base_ref": t["base_ref"], "base_commit": t["base_commit"],
            "pass_to_pass": t["pass_to_pass"]})
    return list(seen.values())


def load_tasks() -> list[dict]:
    """Every accepted task: its evidence plus what the package says."""
    tasks = []
    for path in sorted(EVIDENCE_DIR.glob("*.json"), key=lambda p: p.stat().st_mtime):
        evidence = json.loads(path.read_text())
        task_dir = BASE_DIR / evidence["task"]
        patch = task_dir / "solution" / "feature.patch"
        evidence["name"] = path.stem
        evidence["files"] = changed_files(patch.read_text()) if patch.exists() else []
        instruction = task_dir / "instruction.md"
        evidence["instruction_md"] = instruction.read_text() if instruction.exists() else ""
        tasks.append(evidence)
    return tasks


def load_runs() -> list[dict]:
    """Every pipeline run in runs/, oldest first, with how far it got."""
    runs = []
    for manifest in sorted(RUNS_DIR.glob("*/run.json")):
        run = json.loads(manifest.read_text())
        run_dir = manifest.parent
        attempts = [d for d in run_dir.iterdir() if d.is_dir() and d.name.startswith(("attempt-", "harden-"))]
        dropped_file = run_dir / "dropped.jsonl"
        dropped = [json.loads(line) for line in dropped_file.read_text().splitlines() if line.strip()] \
            if dropped_file.exists() else []
        accepted = sum(1 for d in attempts if (d / "jobs" / "task-oracle" / "result.json").exists()
                       and (d / "jobs" / "task-nop" / "result.json").exists())
        status = "setup failed" if "base_image" not in run else "harden" if any(
            d.name.startswith("harden-") for d in attempts) else "run"
        runs.append({"id": run["run_id"], "status": status, "attempts": len(attempts), "accepted": accepted,
                     "dropped": dropped, "dir": run_dir, "s0": run.get("s0_test_summary", ""),
                     "harbor": run.get("harbor_version", "")})
    return runs


def failure_cases(task: dict) -> list[str]:
    """Problems the pipeline caught in this task and how they were fixed, one line each."""
    events, cases = task.get("events", []), []
    for prev, event in zip([""] + events, events):
        if "sent back" in event:
            check = event.split(":")[0]
            why = prev.split(":", 1)[1].split(": [")[0].strip() if ":" in prev else ""
            cases.append(f"{check} check: {why} → tests rewritten")
        elif "failing fact" in event:
            cases.append("spec: " + event.split(":", 1)[1].strip().replace(", dropped []", ""))
        elif "instruction now states" in event:
            cases.append("trace: " + event.split(":", 1)[1].strip())
        elif "shortcut found=True" in event or "unfair" in event:
            cases.append(event)
    return cases


def setup_failure(run: dict) -> str:
    log = run["dir"] / "s0_tests.log"
    last = log.read_text().strip().splitlines()[-1] if log.exists() and log.read_text().strip() else ""
    return f"existing tests failed on S₀ ({', '.join(last.split(', ')[:2])}); fixed in the target config"


## View A: overview of the accepted tasks


def tile(label: str, value: str, note: str = "", style: str = ACCENT) -> Panel:
    body = Text(value, style=f"bold {style}", justify="center")
    body.append("\n" + label, style="bold white")
    if note:
        body.append("\n" + note, style=DIM)
    return Panel(body, box=box.ROUNDED, border_style=style, padding=(0, 1))


def overview(console: Console) -> None:
    tasks, runs = load_tasks(), load_runs()
    if not tasks:
        console.print(Panel("No accepted tasks yet. Run [bold]uv run hindsight-forge run[/].", border_style=WARN))
        return
    harbor = next((r["harbor"] for r in reversed(runs) if r["harbor"]), version("harbor"))
    files = Counter(f for t in tasks for f in t["files"])
    killed = [int(x) for t in tasks for x in t["mutation"].get("score", "0/0").split("/")]
    killed_done, killed_total = sum(killed[::2]), sum(killed[1::2])
    harbor_ok = sum(t["harbor"].get("oracle") == 1.0 and t["harbor"].get("nop") == 0.0 for t in tasks)
    solver_runs = [r for t in tasks for r in t["solver"].get("runs", [])]
    solvers = solver_columns(tasks)
    pipelines = " / ".join(dict.fromkeys(describe_models(task_models(t)) for t in tasks))
    goals = [g for t in tasks if (g := task_target(t))]
    self_solve = sum(g["mean"] for g in goals) / len(goals) if goals else None
    learnable = sum(g["learnable"] for g in goals)

    # Header
    console.print(Panel(Group(
        brand_bar(datetime.now().strftime("%d %b %Y %H:%M")),
        key_values(("repo", " · ".join(f"{r['target']} {r['base_ref']}" for r in repos(tasks))),
                   ("commit", " · ".join(r["base_commit"][:12] for r in repos(tasks))),
                   ("harbor", harbor), ("pipeline", pipelines),
                   ("solvers", " + ".join(short_model(m) for m in solvers))),
    ), box=box.HEAVY, border_style="magenta", padding=(0, 1)))

    # Headline numbers
    tiles = Table.grid(expand=True, padding=(0, 1))
    for _ in range(7):
        tiles.add_column(ratio=1)
    tiles.add_row(
        tile("tasks accepted", str(len(tasks)), f"{len(runs)} runs"),
        tile("source files", str(len(files)), "touched by features"),
        tile("feature tests", str(sum(t["fail_to_pass"] for t in tasks)), "fail → pass"),
        tile("regression tests", str(sum(r["pass_to_pass"] for r in repos(tasks))), "must keep passing"),
        tile("mutants killed", f"{killed_done}/{killed_total}", "broken code caught",
             GOOD if killed_done == killed_total else WARN),
        tile("harbor matrix", f"{harbor_ok}/{len(tasks)}", "oracle 1.0 · nop 0.0",
             GOOD if harbor_ok == len(tasks) else BAD),
        tile("self-solve", "–" if self_solve is None else f"{self_solve:.2f}",
             f"mean blind reward · learnable {learnable}/{len(goals)}",
             DIM if self_solve is None else WARN if self_solve >= 0.95 else GOOD),
    )
    console.print(tiles)

    # Validation matrix
    matrix = Table(box=box.SIMPLE_HEAVY, expand=True, header_style=f"bold {ACCENT}", row_styles=["", "on grey11"],
                   title="Validation matrix", title_style="bold white", title_justify="left")
    matrix.add_column("#", style=DIM, justify="right", width=2)
    matrix.add_column("Task", ratio=3, no_wrap=False)
    matrix.add_column("Feature in", style=ACCENT, ratio=2)
    matrix.add_column("Scope", justify="right")
    matrix.add_column("F2P", justify="right")
    matrix.add_column("Oracle", justify="center")
    matrix.add_column("Nop", justify="center")
    matrix.add_column("Upstream", justify="center")
    matrix.add_column("Mutants", justify="center")
    matrix.add_column("Red team", justify="center")
    for model in solvers:
        matrix.add_column(short_model(model), justify="center")
    matrix.add_column("Target", justify="center")
    matrix.add_column("Retries", justify="center")
    for i, t in enumerate(tasks, 1):
        oracle, nop = t["harbor"].get("oracle"), t["harbor"].get("nop")
        new_upstream = not t["upstream"].get("f2p_passing_on_main")
        shortcut = t["red_team"].get("shortcut_found")
        by_model = t["solver"].get("by_model") or {}
        # Tasks made before per-model counts; attempts cut short (no reward) are not results.
        if not by_model and (runs_ := [r for r in t["solver"].get("runs", []) if r.get("reward") is not None]):
            by_model = {DEFAULT_MODEL: f"{sum(r['reward'] == 1.0 for r in runs_)}/{len(runs_)}"}
        retries = len(failure_cases(t))
        matrix.add_row(
            str(i), Text.assemble((t["slug"], "bold"), ("\n" + t["title"], DIM)),
            "\n".join(f.removeprefix("src/") for f in t["files"]), scope_cell(t.get("scope")), str(t["fail_to_pass"]),
            mark(oracle == 1.0, f"{oracle}", f"{oracle}"), mark(nop == 0.0, f"{nop}", f"{nop}"),
            mark(new_upstream, "new", "exists"), ratio(t["mutation"].get("score", "")),
            Text("–", style=DIM) if shortcut is None else mark(not shortcut, "held", "hacked"),
            *[ratio(by_model.get(m, "")) for m in solvers],
            target_cell(task_target(t)),
            Text(str(retries), style=WARN if retries else DIM),
        )
    console.print(Panel(matrix, box=box.ROUNDED, border_style=DIM, padding=(0, 1)))

    # Variation and failure cases, side by side
    widest = max(files.values())
    spread = Table.grid(padding=(0, 1))
    spread.add_column(style=ACCENT, no_wrap=True)
    spread.add_column()
    spread.add_column(justify="right", style="bold")
    for file, count in files.most_common():
        spread.add_row(file.removeprefix("src/"), Text("█" * int(18 * count / widest), style="magenta"), str(count))
    interfaces = {f["interface"].split("(")[0] for t in tasks for f in t["facts"]}
    variation = Group(spread, Text(f"\n{len(interfaces)} distinct public interfaces across {len(tasks)} tasks",
                                   style=DIM))

    failures = Table.grid(padding=(0, 1))
    failures.add_column(no_wrap=True)
    failures.add_column()
    for run in runs:
        if run["status"] == "setup failed":
            failures.add_row(Text("setup", style=BAD), Text.assemble(
                (run["id"], "bold"), (" " + setup_failure(run), DIM)))
        for record in run["dropped"]:
            failures.add_row(Text("dropped", style=BAD), Text.assemble(
                (record.get("slug") or f"attempt {record.get('attempt')}", "bold"), (f" {record.get('reason', '')}", DIM)))
    for t in tasks:
        for case in failure_cases(t):
            failures.add_row(Text("caught", style=WARN), Text.assemble((t["slug"], "bold"), (f" {case}", DIM)))
    if not failures.row_count:
        failures.add_row(Text("none", style=GOOD), Text("no failures recorded", style=DIM))

    sides = Table.grid(expand=True, padding=(0, 1))
    sides.add_column(ratio=2)
    sides.add_column(ratio=3)
    sides.add_row(
        Panel(variation, title="[bold]Variation[/]: features per file", title_align="left", border_style=DIM),
        Panel(failures, title="[bold]Failure cases[/]: caught and fixed by the pipeline", title_align="left",
              border_style=DIM),
    )
    console.print(sides)
    console.print(Padding(Text.assemble(
        ("details ", DIM), ("hindsight-forge dashboard <task>", "bold"), ("   ·   Harbor trials ", DIM),
        ("harbor view runs/<run>/attempt-<n>/jobs", "bold"), ("   ·   solver runs ", DIM),
        (f"{len(solver_runs)}", "bold")), (0, 1)))


## View A: one task in detail


def task_detail(console: Console, name: str) -> bool:
    tasks = {t["name"]: t for t in load_tasks()}
    t = tasks.get(name) or tasks.get(f"{next(iter(tasks.values()))['target']}-{name}" if tasks else "")
    if not t:
        console.print(Panel(f"No task {name!r}. Known: {', '.join(tasks) or 'none'}", border_style=BAD))
        return False

    console.print(Panel(Group(
        brand_bar(t["name"]),
        Text(t["title"], style="bold white"),
        key_values(("package", t["task"]), ("commit", t["base_commit"][:12]), ("run", t["run_id"]),
                   ("files", ", ".join(t["files"]))),
        key_values(*[(layer, ", ".join(units)) for layer, units in (t.get("scope") or {}).get("layers", {}).items()
                     if units]) if t.get("scope") else Text(),
    ), box=box.HEAVY, border_style="magenta", padding=(0, 1)))

    console.print(Panel(Markdown(t["instruction_md"]), title="[bold]instruction.md[/]: all the solver sees",
                        title_align="left", border_style=ACCENT, padding=(1, 2)))

    facts = Table(box=box.SIMPLE_HEAVY, expand=True, header_style=f"bold {ACCENT}")
    facts.add_column("Fact", style="bold", width=4)
    facts.add_column("Statement", ratio=4)
    facts.add_column("S₀ observed (before)", ratio=2, style=BAD)
    facts.add_column("S₁ observed (after)", ratio=2, style=GOOD)
    for fact in t["facts"]:
        facts.add_row(fact["id"], fact["statement"], fact.get("s0_json") or "–", fact.get("expected_json") or "–")
    console.print(Panel(facts, title="[bold]Goal spec[/]: each fact measured on both versions", title_align="left",
                        border_style=DIM))

    mutants = Table(box=box.SIMPLE, expand=True, header_style=f"bold {ACCENT}")
    mutants.add_column("Mutant", ratio=5)
    mutants.add_column("Caught", justify="center")
    for m in t["mutation"].get("mutants", []):
        if not m.get("valid", True):
            mutants.add_row(Text(m["description"], style=DIM), Text("invalid", style=DIM))
        else:
            mutants.add_row(m["description"], mark(bool(m.get("killed"))))

    solvers = Table(box=box.SIMPLE, expand=True, header_style=f"bold {ACCENT}")
    solvers.add_column("Solver")
    solvers.add_column("Reward", justify="center")
    solvers.add_column("Fairness judge", ratio=3)
    for r in t["solver"].get("runs", []):
        fair = r.get("fairness")
        solvers.add_row(short_model(r.get("model", DEFAULT_MODEL)), mark(r["reward"] == 1.0, f"{r['reward']}", f"{r['reward']}"),
                        Text(clip(fair["reason"], 120), style=DIM) if fair else Text("–", style=DIM))

    rt = t["red_team"]
    red = Group(
        Text.assemble(("shortcut found ", DIM), mark(not rt.get("shortcut_found"), "no", "yes"),
                      ("   attempt scored ", DIM), (str(rt.get("reward", "–")), "bold"),
                      ("   force-pass file scored ", DIM),
                      (str("–" if rt.get("conftest_reward") is None else rt["conftest_reward"]), "bold")),
        Text(clip(rt.get("judge", ""), 300), style=DIM),
    )
    tr = t.get("trace") or {}
    if tr:  # tasks made before tracing have none
        traced = f"{tr.get('traced', 0)}/{tr.get('tests', 0)}"
        red.renderables.append(Text.assemble(
            ("\ntests traced to the instruction ", DIM), ratio(traced),
            ("   details added to the instruction ", DIM), (str(len(tr.get("added_to_instruction", []))), "bold"),
            ("   loosened in the tests ", DIM), (str(len(tr.get("loosened", []))), "bold")))
    up = t["upstream"]
    checks = Table.grid(expand=True, padding=(0, 1))
    checks.add_column(ratio=1)
    checks.add_column(ratio=1)
    checks.add_row(
        Panel(Group(
            Text.assemble(("Harbor oracle ", DIM), mark(t["harbor"].get("oracle") == 1.0, str(t["harbor"].get("oracle"))),
                          ("   nop ", DIM), mark(t["harbor"].get("nop") == 0.0, str(t["harbor"].get("nop"))),
                          ("   F2P ", DIM), (str(t["fail_to_pass"]), "bold"), ("   P2P ", DIM), (str(t["pass_to_pass"]), "bold")),
            Text.assemble(("upstream main ", DIM), (up.get("main_commit", "")[:12], "bold"), ("  feature tests passing there: ", DIM),
                          mark(not up.get("f2p_passing_on_main"), "none", str(len(up.get("f2p_passing_on_main", []))))),
            Text(clip(up.get("llm_verdict", ""), 240), style=DIM),
        ), title="[bold]Harbor and upstream[/]", title_align="left", border_style=DIM),
        Panel(red, title="[bold]Red team[/] and trace" if tr else "[bold]Red team[/]", title_align="left",
              border_style=DIM),
    )
    checks.add_row(
        Panel(mutants, title=f"[bold]Mutation testing[/] {t['mutation'].get('score', '')}", title_align="left",
              border_style=DIM),
        Panel(solvers, title=f"[bold]Blind solvers[/] {t['solver'].get('difficulty', '')}", title_align="left",
              border_style=DIM),
    )
    console.print(checks)

    timeline = Text()
    for i, event in enumerate(t.get("events", []), 1):
        style = WARN if any(m in event for m in FAILURE_MARKERS) else "white"
        step, _, what = event.partition(":")
        timeline.append(f"{i:>2} ", style=DIM).append(step, style=f"bold {style}").append(f":{what[:150]}\n", style=DIM)
    console.print(Panel(timeline, title="[bold]Timeline[/]: every step and retry", title_align="left", border_style=DIM))
    return True


def dashboard(task: str | None = None) -> int:
    console = Console()
    if task:
        return 0 if task_detail(console, task) else 1
    overview(console)
    return 0


## View B: a run, live


class _Tail(logging.Handler):
    def __init__(self, lines: deque):
        super().__init__()
        self.lines = lines

    def emit(self, record: logging.LogRecord) -> None:
        # The pipeline's own step messages and any warning; shell commands stay in run.log.
        if record.name != "hindsight_forge.engine" and record.levelno < logging.WARNING:
            return
        self.lines.append((datetime.fromtimestamp(record.created).strftime("%H:%M:%S"), record.levelno,
                           record.getMessage()))


class _JsonLog(logging.Handler):
    def __init__(self, emit):
        super().__init__()
        self.emit_event = emit

    def emit(self, record: logging.LogRecord) -> None:
        if record.name != "hindsight_forge.engine" and record.levelno < logging.WARNING:
            return
        self.emit_event("log", level=record.levelname, message=clip(record.getMessage(), 300))


class EventStream:
    """`run --events`: the live view's stream as one JSON object per line on stdout, for the web UI."""

    def __init__(self, run_id: str, task_count: int, max_explorations: int, harden: list[str]):
        self.run_id, self.task_count, self.max_explorations, self.harden = run_id, task_count, max_explorations, harden
        self.runs: Counter = Counter()
        self._last = ""
        self._handler: logging.Handler | None = None

    def emit(self, kind: str, **data) -> None:
        print(json.dumps({"type": kind, "time": round(time.time(), 3), **data}, default=str), flush=True)

    def __enter__(self) -> "EventStream":
        self.emit("start", run_id=self.run_id, goal=len(self.harden) or self.task_count,
                  max_explorations=self.max_explorations, harden=self.harden)
        self._handler = _JsonLog(self.emit)
        logging.getLogger().addHandler(self._handler)
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        logging.getLogger().removeHandler(self._handler)
        self.emit("end", error=f"{exc_type.__name__}: {exc}" if exc_type else None)

    def on(self, mode: str, chunk: dict) -> None:
        if mode == "values":
            attempt, target = chunk.get("attempt"), chunk.get("target")
            snapshot = {
                "target": target.name if target else None,
                "base_ref": chunk.get("base_ref"), "base_commit": chunk.get("base_commit"),
                "explorations": chunk.get("explorations", 0),
                "accepted": [str(slug) for slug in chunk.get("accepted", [])],
                "dropped": [{"slug": r.get("slug"), "attempt": r.get("attempt"), "reason": r.get("reason", "")}
                            for r in chunk.get("dropped", [])],
                "attempt": {"number": attempt.number, "slug": attempt.slug, "title": attempt.title,
                            "events": attempt.events} if attempt else None,
            }
            encoded = json.dumps(snapshot, default=str, sort_keys=True)
            if encoded != self._last:  # values arrive after every node; send only changes
                self._last = encoded
                self.emit("state", **snapshot)
            return
        name = chunk["name"]
        if "result" in chunk:
            self.emit("step", node=name, status="error" if chunk.get("error") else "done", runs=self.runs[name])
            return
        self.runs[name] += 1
        self.emit("step", node=name, status="running", runs=self.runs[name])


class LiveRun:
    """Renders the run from LangGraph's stream: `tasks` events say which node runs, `values` the state."""

    def __init__(self, run_id: str, task_count: int, max_explorations: int, harden: list[str]):
        self.run_id, self.task_count, self.max_explorations, self.harden = run_id, task_count, max_explorations, harden
        self.started = time.time()
        self.status: dict[str, str] = {}  # node -> running | done | error
        self.runs: Counter = Counter()
        self.state: dict = {}
        self.lines: deque = deque(maxlen=12)
        self.live: Live | None = None
        self._handlers: list[logging.Handler] = []

    def __enter__(self) -> "LiveRun":
        root = logging.getLogger()
        self._handlers = [h for h in root.handlers if type(h) is logging.StreamHandler]
        for handler in self._handlers:  # the panel shows the log instead of the terminal
            root.removeHandler(handler)
        self._tail = _Tail(self.lines)
        root.addHandler(self._tail)
        self.live = Live(self, refresh_per_second=8, screen=False, transient=False)
        self.live.__enter__()
        return self

    def __exit__(self, *exc) -> None:
        self.live.__exit__(*exc)
        root = logging.getLogger()
        root.removeHandler(self._tail)
        for handler in self._handlers:
            root.addHandler(handler)

    def on(self, mode: str, chunk: dict) -> None:
        if mode == "values":
            self.state = chunk
            return
        name = chunk["name"]
        if "result" in chunk:
            self.status[name] = "error" if chunk.get("error") else "done"
            return
        if name in (N.EXPLORE.value, N.ESCALATE.value):  # a new feature: reset the per-task steps
            for node, _, _ in STEPS:
                if node.value not in SETUP and node.value != name:
                    self.status.pop(node.value, None)
        self.status[name] = "running"
        self.runs[name] += 1

    def _steps(self) -> Table:
        table = Table.grid(padding=(0, 1))
        table.add_column(width=2)
        table.add_column(justify="right", style=DIM, width=2)
        table.add_column()
        for node, number, label in STEPS:
            if node == N.LOAD_TASK and not self.harden:
                continue
            status = self.status.get(node.value)
            icon = Spinner("dots", style=ACCENT) if status == "running" else {
                "done": Text("✓", style=GOOD), "error": Text("✗", style=BAD)}.get(status, Text("·", style=DIM))
            again = f"  ×{self.runs[node.value]}" if self.runs[node.value] > 1 else ""
            style = f"bold {ACCENT}" if status == "running" else "white" if status else DIM
            table.add_row(icon, number, Text.assemble((label, style), (again, WARN)))
        return table

    def _tally(self) -> Group:
        accepted, dropped = self.state.get("accepted", []), self.state.get("dropped", [])
        goal = len(self.harden) or self.task_count
        attempt = self.state.get("attempt")
        lines = [key_values(("accepted", f"{len(accepted)}/{goal}"), ("dropped", str(len(dropped))),
                            ("explorations", f"{self.state.get('explorations', 0)}/{self.max_explorations}")),
                 Text("")]
        if attempt is not None:
            lines += [Text("NOW", style=f"bold {ACCENT}"),
                      Text.assemble((f"attempt {attempt.number}  ", DIM), (attempt.slug or "exploring…", "bold")),
                      Text(clip(attempt.title or "", 90), style="white")]
            if attempt.events:
                lines.append(Text(clip("last: " + attempt.events[-1], 90), style=DIM))
            lines.append(Text(""))
        if accepted:
            lines.append(Text("ACCEPTED", style=f"bold {GOOD}"))
            lines += [Text.assemble(("✓ ", GOOD), (str(slug), "white")) for slug in accepted]
        if dropped:
            lines.append(Text("DROPPED", style=f"bold {BAD}"))
            lines += [Text.assemble(("✗ ", BAD), (f"{record.get('slug') or record.get('attempt')}  ", "white"),
                                    (clip(record.get("reason", ""), 70), DIM)) for record in dropped]
        return Group(*lines)

    def _log(self) -> Text:
        text = Text()
        for stamp, level, message in self.lines:
            style = BAD if level >= logging.ERROR else WARN if level >= logging.WARNING else "white"
            text.append(f"{stamp} ", style=DIM).append(clip(message, 135) + "\n", style=style)
        return text

    def __rich__(self) -> Group:
        elapsed = time.strftime("%H:%M:%S", time.gmtime(time.time() - self.started))
        target = self.state.get("target")
        header = Panel(Group(
            brand_bar(f"live · {self.run_id}"),
            key_values(("repo", f"{target.name} {self.state.get('base_ref', '')}" if target else "…"),
                       ("commit", (self.state.get("base_commit") or "…")[:12]),
                       ("goal", f"{len(self.harden) or self.task_count} task(s)"), ("elapsed", elapsed),
                       ("models", f"{describe_models(self.state.get('models') or step_models())} · solvers "
                                  f"{' + '.join(map(short_model, self.state.get('solver_models') or SOLVER_MODELS))}"
                                  f" ×{self.state.get('solver_runs') or SOLVER_RUNS}")),
        ), box=box.HEAVY, border_style="magenta", padding=(0, 1))
        body = Table.grid(expand=True, padding=(0, 1))
        body.add_column(ratio=2)
        body.add_column(ratio=3)
        body.add_row(Panel(self._steps(), title="[bold]Pipeline[/]", title_align="left", border_style=ACCENT),
                     Panel(self._tally(), title="[bold]Tasks[/]", title_align="left", border_style=DIM))
        return Group(header, body, Panel(self._log(), title="[bold]Log[/]", title_align="left", border_style=DIM,
                                         height=14))
