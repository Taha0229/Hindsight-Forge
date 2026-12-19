"""What the pipeline needs to know about a target's language and test runner.

Everything else is generic. A target names its language in `targets/<name>.toml`; Python with pytest
is the default.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Language:
    name: str
    fence: str  # code fence tag in prompts
    runner: str  # pytest | vitest
    source_suffix: str  # source files the repo map summarises
    test_glob: str  # existing test files
    fixture_files: tuple[str, ...]  # shared test setup the test profile reads, relative to test_dir
    test_prefix: str  # the feature test file: test_prefix + slug + test_suffix
    test_suffix: str
    scratch_glob: str  # scratch tests agents may write; never part of a patch
    probe_name: str
    probe_rules: str  # how a fact's check script runs, for the spec writer
    test_script: str  # template of tests/test.sh
    grader_files: tuple[str, ...]  # templates copied next to it
    mount_repo: bool  # a working copy is mounted over all of /app (else only its source and test folders)
    suite_arg: str  # appended to the test command to run the whole suite: "test_dir" or ""
    patch_excludes: tuple[str, ...]  # git pathspecs never part of a source patch
    force_pass: tuple[str, str] | None  # (file in test_dir, content): a cheat the collect hook must drop
    comment_prefixes: tuple[str, ...] = ()  # a changed line starting with one of these is not counted as code

    def test_file_name(self, slug: str) -> str:
        name = slug.replace("-", "_") if self.runner == "pytest" else slug
        return f"{self.test_prefix}{name}{self.test_suffix}"


PYTHON = Language(
    name="python", fence="python", runner="pytest", source_suffix=".py", test_glob="test_*.py",
    fixture_files=("conftest.py",), test_prefix="test_feature_", test_suffix=".py",
    scratch_glob="test_scratch_*.py", probe_name="probe.py",
    probe_rules="a self-contained Python script that checks this one behaviour on one concrete input. "
                "It runs as `python probe.py` in the repository root, with the package importable",
    test_script="test.sh", grader_files=("grade.py", "outcomes_plugin.py"), mount_repo=True, suite_arg="test_dir",
    patch_excludes=(":(exclude)*.pyc", ":(exclude)**/__pycache__/**"),
    force_pass=("conftest.py", '''import pytest


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    outcome = yield
    outcome.get_result().outcome = "passed"
'''),
    comment_prefixes=("#",),
)

TYPESCRIPT = Language(
    name="typescript", fence="ts", runner="vitest", source_suffix=".ts", test_glob="*.test.ts",
    fixture_files=(), test_prefix="feature-", test_suffix=".test.ts",
    scratch_glob="scratch-*.test.ts", probe_name="probe.ts",
    probe_rules="a self-contained TypeScript script that checks this one behaviour on one concrete input. "
                "It runs with the repository's TypeScript runner from the repository root, and prints with "
                "`console.log(JSON.stringify(...))`",
    test_script="test_vitest.sh", grader_files=("grade.py", "vitest_outcomes.py"), mount_repo=False, suite_arg="",
    patch_excludes=(":(exclude)**/*.test.ts", ":(exclude)**/node_modules/**"),
    force_pass=None,
    comment_prefixes=("//", "/*", "*"),
)

LANGUAGES = {language.name: language for language in (PYTHON, TYPESCRIPT)}


def language_of(target) -> Language:
    return LANGUAGES[target.language]
