from typing import Any

from pydantic import BaseModel, Field


class EnvironmentSpec(BaseModel):
    """How to build and test the target inside Docker."""

    base_image: str
    system_packages: list[str] = Field(default_factory=list)  # apt packages the tests need
    install: str  # run in the repo root at image build time
    test_command: str  # test runner, run in the repo root; test_dir or a file is appended
    probe_command: str = "python {probe}"  # runs a fact's check script, in the repo root
    env: dict[str, str] = Field(default_factory=dict)  # ENV lines of the image (e.g. a tool's PATH)


class Layer(BaseModel):
    """One layer of a target's code, for `--depth`."""

    paths: list[str] = Field(default_factory=list)  # file globs from the repo root, or `file::Name` (Python)
    hint: str = ""  # what lives here, for the explorer


class Scope(BaseModel):
    """How big a feature can be in this target, and its code layers (`[scope]` in the target file).

    Code no layer lists is in the middle. The most specific (longest) matching entry wins.
    """

    max_files: int = 5  # breadth level 3: source files changed
    max_lines: int = 300  # breadth level 3: lines changed
    breadth_exclude: list[str] = Field(default_factory=list)  # globs not counted as breadth (e.g. translations)
    interface: Layer = Field(default_factory=Layer)  # what users call
    middle: Layer = Field(default_factory=Layer)
    core: Layer = Field(default_factory=Layer)  # the engine underneath


class Target(BaseModel):
    """One repository to generate tasks from (`targets/<name>.toml`)."""

    name: str
    language: str = "python"  # python (pytest) or typescript (vitest): see languages.py
    repo_url: str
    ref: str = "latest"  # release tag, or "latest" for the newest release tag
    license: str
    src_dirs: list[str] = Field(default_factory=lambda: ["src"])
    test_dir: str = "tests"
    map_exclude: list[str] = Field(default_factory=list)  # globs under src_dirs the repo map leaves out
    probe_hint: str = ""  # how a check script imports the package, for the spec writer
    environment: EnvironmentSpec
    scope: Scope = Field(default_factory=Scope)


class Fact(BaseModel):
    """One checkable behaviour of the goal spec (step 7), measured in step 9."""

    id: str
    statement: str
    interface: str
    outcome: str
    check_code: str
    predicted_json: str
    expected_json: str | None = None  # measured on S₁
    s0_json: str | None = None  # measured on S₀


class Attempt(BaseModel):
    """One exploration and the task written from it."""

    number: int
    escalation: int = 0  # times the explorer built on its own easy feature
    reloaded: bool = False  # an accepted task checked again (harden): never escalated
    fallback: "Attempt | None" = None  # the easy version, accepted if the harder one is dropped
    dir: str  # runs/<run_id>/attempt-<n>
    task_dir: str  # the Harbor task package being built
    s1_dir: str | None = None  # S₀ + feature.patch, a working copy on the host
    explorer_summary: str = ""
    diff_report: str = ""
    slug: str = ""
    title: str = ""
    facts: list[Fact] = Field(default_factory=list)
    instruction: str = ""
    test_code: str = ""
    feedback: str = ""  # why the tests must change (oracle, nop, mutants, red team, solvers)
    f2p: list[str] = Field(default_factory=list)
    fix_rounds: dict[str, int] = Field(default_factory=dict)  # per check
    upstream: dict[str, Any] = Field(default_factory=dict)
    mutation: dict[str, Any] = Field(default_factory=dict)
    red_team: dict[str, Any] = Field(default_factory=dict)
    trace: dict[str, Any] = Field(default_factory=dict)  # each test's instruction quotes, and the fixes
    solver: dict[str, Any] = Field(default_factory=dict)
    events: list[str] = Field(default_factory=list)  # validation evidence, in order
    scope: dict[str, Any] = Field(default_factory=dict)  # breadth and depth of the change (scope.measure)
    drop_reason: str = ""


class ForgeInput(BaseModel):
    target_name: str
    run_id: str
    task_count: int = 5  # accepted tasks to produce
    max_explorations: int = 12
    skip: list[str] = Field(default_factory=list)  # optional checks to skip: red_team, solver
    harden: list[str] = Field(default_factory=list)  # accepted tasks to send through the checks again
    harden_from: str = "red_team"  # where they re-enter: red_team, or trace (every check from the trace on)
    repo: str | None = None  # local clone or URL to read the target from; default: the target's repo_url
    ref: str | None = None  # release tag or 40-character commit; default: the target's ref
    models: dict[str, str] = Field(default_factory=dict)  # model per step (config.MODEL_STEPS); missing: the defaults
    solver_models: list[str] = Field(default_factory=list)  # blind solvers; empty: config.SOLVER_MODELS
    solver_runs: int = 0  # attempts per solver model; 0: config.SOLVER_RUNS
    solver_agent: str = ""  # claude-code or deep; empty: config.SOLVER_AGENT
    target_model: str = ""  # whose difficulty is measured; empty: the explorer's model
    ambition: str = ""  # standard or hard; empty: config.EXPLORER_AMBITION
    escalate: int = -1  # times an easy task goes back to the explorer; -1: config.ESCALATIONS
    breadth: str = ""  # how much code a feature must span: a level 0-3 or "files=N,lines=M"; empty: config.BREADTH
    depth: int = -1  # how far down the code's layers it must go, 0-3; -1: config.DEPTH


class ForgeState(ForgeInput):
    run_dir: str | None = None
    target: Target | None = None
    min_files: int = 0  # the breadth, resolved: source files and lines a feature must change
    min_lines: int = 0

    ## Step 1: pin the commit
    repo_cache: str | None = None  # bare clone used for all git lookups
    base_ref: str | None = None  # the release tag
    base_commit: str | None = None  # its full 40-character hash
    harbor_version: str | None = None

    ## Step 2: build the base image (S₀)
    base_image: str | None = None  # Docker image tag of S₀
    s0_test_summary: str | None = None  # last line of the test run on S₀
    s0_src: str | None = None  # pristine source at base_commit, on the host
    p2p_path: str | None = None  # existing tests that pass on S₀

    ## Step 3: map the repo
    repo_map: str = ""
    test_profile: str = ""

    ## Steps 4-17
    explorations: int = 0
    attempt: Attempt | None = None
    accepted: list[str] = Field(default_factory=list)  # task slugs
    dropped: list[dict[str, Any]] = Field(default_factory=list)
