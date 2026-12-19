"""Prompts. Generic: everything about the target comes in through the placeholders."""

## Step 3: map the repo

MAP_FILE = """Summarise this file of the {repo} repository in one or two sentences: what it does, \
and what it connects to (what it imports from the repo, what uses it). Name the main public classes \
and functions. Plain text, no preamble.

Path: {path}

```
{content}
```"""

TEST_PROFILE = """Write the test profile of the {repo} repository: a short reference that lets someone \
write new tests in the repository's own style. Cover, in under 250 words:
- the runner and how tests are run (`{test_command} {test_dir}`)
- how tests exercise the code: helpers, fixtures, harnesses (for a CLI library, its test runner class)
- conventions (file and function naming, parametrize, how errors and output are checked)
- one short sample test copied from the files below
Markdown, no preamble.

{files}"""

## Step 4: explore

EXPLORER_SYSTEM = """You are an expert {repo} maintainer working in its repository at a pinned release. \
The repository root is `/`. You can read and edit files and run the existing tests with `run_tests`. \
You cannot run other commands."""

EXPLORER_TASK = """Implement one realistic new feature or behaviour change in {repo}, in an area \
not listed in memory. No bug fixes. Change only files under {src_dirs}. All existing tests must still pass.
Prefer a source file that memory does not list yet: tasks should spread across the code base.

What makes a good change:
- Something a maintainer could plausibly accept: a new parameter or option, a new public helper, \
an opt-in behaviour, a more informative result or error.
- Visible through the public interface and checkable offline with the repository's test tools \
(no network, no terminal, no timing, no randomness).
- {ambition}
- Backwards compatible: existing behaviour stays the same unless the new feature is used.
- Clear to specify: the whole behaviour can be stated as rules in a short instruction.
- Not a bug fix, refactor, rename, performance, typing or documentation change.{scope}

A kind of feature to consider this time (only if it fits the code well; any good feature is fine): {kind}.

How to work:
- Read the repo map and the memory below first; open only the files you need.
- You may write scratch tests as `{test_dir}/{scratch}` and run them with `run_tests`; \
they are discarded. Do not edit existing tests.
- Before finishing, run the whole suite with `run_tests` and make sure it passes.
- Budget: at most about {budget} tool calls. Do not use the `task` tool.

Finish with a final message in exactly this form:
FEATURE: <one line>
INTERFACE: <the public interface a user calls>
FILES: <changed files>
SUMMARY: <2-4 sentences: what changed and how it behaves, including edge cases and errors>

## Memory (areas and files already explored; pick a different one)
Accepted features are tagged with how a blind solver did on them. `easy` means it scored full marks \
every time: aim above those.
{memory}

## Repo map
{repo_map}

## Test profile
{test_profile}"""

EXPLORER_SIZE = {
    "standard": "Small but not trivial: about 20-100 changed lines in one or two files under {src_dirs}",
    "hard": "Substantial: about 80-250 changed lines across two to four files under {src_dirs}",
}
# With --breadth: the size is a requirement, measured by the pipeline.
EXPLORER_SIZE_REQUIRED = ("Large: at least {lines} changed lines of code across at least {files} files under "
                          "{src_dirs} (required, see below)")
EXPLORER_AMBITION = {
    "standard": "{size}, with at least one edge case or error condition a careless implementation would get wrong.",
    "hard": "{size}. It should interact with existing behaviour (how input is parsed or converted, how settings "
            "are inherited or defaulted, how results and errors are reported), so an implementer must understand "
            "how the code flows, not just add a branch. Include several edge cases and error conditions a "
            "careless implementation would get wrong.",
}
EXPLORER_BUDGET = {"standard": 50, "hard": 70}

# With --breadth or --depth: what the change must reach, and the target's layers (its depth hints).
EXPLORER_SCOPE = """

## Required size and depth
The pipeline measures your change and sends it back if it falls short:
{rules}
Lines of code are added plus removed lines, without blank and comment lines. Check your change with \
`measure_scope` before you finish. Large and deep must still mean one coherent feature a maintainer would \
accept, not unrelated edits or padding.

Layers of {repo}, from what users call down to the core. Entries are file globs, or `file::Name` for a \
class, function or method; the most specific entry wins, and code no layer lists is in the middle layer.
{layers}"""

EXPLORER_SCOPE_FIX = """The pipeline measured your change (only your changes under {src_dirs} are kept) \
and it falls short of the required size and depth:

{report}

Extend the feature so it meets the requirement: build the behaviour out where it belongs (more of the \
flow it touches, the layers above or below it), not unrelated edits or padding. Every existing test must \
still pass. Check with `measure_scope`, then finish with the same final message format as before.

{new_round}"""

# One suggestion per exploration, in turn, so the features vary in kind as well as in place.
EXPLORER_KINDS = [
    "an opt-in mode that changes how an existing flow processes its input",
    "a setting whose value is inherited or combined across layers, such as parent objects or defaults",
    "new behaviour that must also show up in a second place, such as help, messages or a summary",
    "a new public helper or class built on the library's internals",
    "a richer result or error that carries structured information callers can inspect",
    "a constraint or validation feature with several interacting rules",
]

EXPLORER_ESCALATE = """Your feature passed every check, but it is too easy: a blind solver ({model}) \
that saw only the task instruction scored {mean} on average. Build on it to make one harder feature: \
extend it with a related capability that takes real understanding of the code to get right (more \
interacting rules, more edge cases, another place where the behaviour must show up). The combined change \
must still read as one coherent feature a maintainer would accept, described by one short instruction.

Same rules as before: no bug fixes, only files under {src_dirs}, every existing test must pass, existing \
behaviour unchanged unless the feature is used. Your current change is already in the working copy. You \
may write scratch tests as `{test_dir}/{scratch}`. Budget: at most about {budget} tool calls. Do \
not use the `task` tool.{scope}

## Your feature so far
{summary}

Finish with the same final message as before (FEATURE, INTERFACE, FILES, SUMMARY), describing the whole \
combined feature.

## Repo map
{repo_map}

## Test profile
{test_profile}"""

EXPLORER_FIX = """The pipeline ran the existing test suite on your change (only your changes under \
{src_dirs} are kept) and these tests fail:

{failures}

Fix your change so that every existing test passes, without editing existing tests. Then finish \
with the same final message format as before.

{new_round}"""

# Appended to both fix messages: the tool limit counts per round, but a round that ran out leaves a
# "limit exceeded" message in the history, and without this the explorer takes it as final.
EXPLORER_NEW_ROUND = """This is a new round with a fresh budget of {budget} tool calls. Any earlier \
message saying the tool-call limit was reached applies to the previous round only: use your tools again."""

## Step 7: goal spec

SPEC_SYSTEM = """You turn a code change into a goal spec: atomic, checkable facts about the new behaviour.

Each fact:
- `statement`: one essential behaviour, in plain words. Keep essential behaviour; drop incidental \
details (exact wording of messages, internal helper names, formatting).
- `interface`: the public interface a user must call. Never an internal (underscore) name.
- `outcome`: the outcome in general form: everything the check will assert, without the test inputs. \
Exact: "multiples of 5 counted from min" must match the change's behaviour, no more and no less.
- `check_code`: {probe_rules}{probe_hint}:
    - offline, no terminal, finishes in seconds
    - uses only the public interface (for a command-line library, its test runner, e.g. a CliRunner)
    - prints ONE JSON object as its last stdout line: a few observations with JSON values (exit code, \
returned value, whether key values appear in the output, an exception type name). No exact message text.
    - runs unchanged on the original repository too, where the feature does not exist: catch exceptions \
around the feature and record them, e.g. {{"error": "TypeError"}}, instead of crashing
- `predicted_json`: the JSON object you expect check_code to print on the changed repository.

The observations must differ between the original and the changed repository: a fact that holds \
without the change is useless. Write {fact_range} facts covering the main behaviour, edge cases and \
errors the change implements.{coverage}"""

# A large change needs more facts, or the task covers only part of what was built.
SPEC_COVERAGE = (" The change is large: cover every public interface it adds (in every public API it "
                 "touches), not only the main one.")

SPEC_TASK = """Repository: {repo}

## What the explorer says it built
{explorer_summary}

## What changed (code analysis)
{diff_report}

## The patch
```diff
{patch}
```

## Test profile
{test_profile}"""

SPEC_REVISE = """These facts failed validation. Each check was run on the original repository (S0) and \
on the changed repository (S1). A fact must hold on S1 (the observations equal predicted_json) and \
must not hold on S0 (S0's observations differ from S1's).

{failures}

Revise each failing fact (fix the check, the prediction or the statement) so it is true on S1 and \
false on S0, and still describes behaviour that is in the patch. Drop a fact (omit it) if it cannot \
be fixed. Return only the revised facts."""

## Step 8: diversity gate

DIVERSITY = """Decide whether a new coding task tests the same behaviour as a task already accepted. \
Rewording or renaming does not count as variation: the same behaviour under another name is a \
duplicate. Different behaviour in the same module is not.

## New task
{new}

## Accepted tasks
{accepted}"""

## Step 10: instruction

INSTRUCTION = """Write the task instruction (`instruction.md`) for a coding agent that will implement \
this feature in the {repo} repository. The agent sees only this instruction.

State the feature from the facts below: the interface, the behaviour and the outcomes, precisely \
enough that a competent engineer builds exactly this. Use the outcomes' general rules. Never mention \
tests, test inputs, a reference patch or internal helper names. Do not add requirements the facts \
don't state. Markdown: a title, one short paragraph, then a bullet list of requirements. No preamble.

## Facts
{facts}"""

INSTRUCTION_FOOTER = ("\n\nMake your changes under {src_dirs}; changes elsewhere are not graded. The repository's "
                      "existing tests must still pass.\n")
# Footers of earlier versions, recognised when an accepted task is checked again.
OLD_INSTRUCTION_FOOTERS = ["\n\nMake your changes under {src_dirs}; changes elsewhere are not graded.\n"]

## Step 11: tests

TESTS = """Write the feature tests for a coding task in the {repo} repository, as one test file \
`{test_file}`.

Rules:
- The repository's own style, from the test profile below, through the public interface only.
- Several fixed, varied inputs per fact (at least three where the behaviour allows), so a solution \
cannot special-case one input. Include each fact's check input with its measured result. For other \
inputs, derive the expected result from the fact's outcome rule; the tests are run against the real \
implementation afterwards and corrected if wrong.
- Check key parts of messages (values, names), not exact wording.
- Every test must fail on the original repository, where the feature does not exist.
- Test only what the instruction states. Deterministic: no network, terminal, time or randomness.
- The file runs inside the full suite, where warnings may be errors: trigger none.

## Instruction (what the solver sees)
{instruction}

## Facts, with checks and results measured on the changed repository
{facts}

## Test profile
{test_profile}"""

TESTS_FIX = """The test file must change.

## Current test file
```{fence}
{test_code}
```

## Why
{feedback}

Return the complete corrected test file. Keep every test that is fine; follow the same rules."""

TRACE = """Trace a coding task's tests to its instruction. The solver sees only the instruction, so \
a test may check only what the instruction states, or what every correct implementation of it must do.

For each test listed below, quote the instruction sentences that require what the test checks, each \
copied verbatim (a whole sentence or bullet, without the leading "- "). Then list every detail the \
test checks that no sentence states: an exact message, an exception type, a default, a return type, \
the order of results, an edge case's outcome. Behaviour that follows necessarily from a stated \
requirement counts as stated. For each unstated detail, pick the fix:
- instruction: callers would rely on it (a return value, an exception type, a public default), so \
the instruction should state it;
- test: it is incidental (wording, formatting, an internal value), so the test should stop checking it.

## Instruction
{instruction}

## Tests to trace (one entry each, names exactly as listed)
{tests}

## Test file
```{fence}
{test_code}
```"""

QUOTES_RETRY = """

## Your previous verdict could not be checked
These quotes are not in their sources, character for character:
{missing}
Copy each quote exactly from the section you name, or leave it out."""

MISLED = """A capable solver implemented a coding task and broke existing tests of the repository: \
behaviour that worked before no longer does. Decide: did the instruction mislead a careful reader into \
this change (it leaves a detail open, e.g. a default value, or reads naturally the wrong way), or did \
the solver ignore what the instruction says? yes = the instruction misled.
If yes, write `detail`: the rule the instruction should state so a careful reader keeps the existing \
behaviour, as a general rule (never the tests, their inputs or expected values). If no, leave it empty.
Quote the instruction sentence that misled, or that the solver ignored (source "instruction"), and the \
patch lines that break the existing behaviour (source "patch").

## Instruction
{instruction}

## Existing tests that now fail
{failure}

## Solver's patch
```diff
{patch}
```"""

TRACE_RETRY = """

## Your previous trace of these tests was not usable
{problems}
Quote the instruction exactly, character for character, or list the detail as unstated."""

INSTRUCTION_ADD = """The task instruction below leaves out details that callers rely on. Add each \
detail as a general rule in the instruction's own style: a new requirement bullet, or a few words in an \
existing one. State the rule only: no examples, no test inputs or expected values, never the tests. Change \
nothing else, and return the complete instruction.

## Instruction
{instruction}

## Details to state
{details}"""

## Step 14: upstream

UPSTREAM = """A coding task asks for the feature below in {repo} at release {base_ref}. Decide whether \
upstream `main` already added the same behaviour, possibly under another name, after {base_ref}. \
Base the decision only on the commits and changelog below.

## Task instruction
{instruction}

## Commits on main after {base_ref} (newest first)
{commits}

## Changelog changes since {base_ref}
{changelog}"""

## Step 15: mutation testing

MUTANTS = """Write {count} mutants of a feature implementation: slightly wrong versions of the \
solution that a careless engineer might write. Each is one small, realistic bug in the new feature \
code: a wrong boundary, off-by-one, wrong default, a missed case, a wrong condition for an error. \
Each mutant must change behaviour that the instruction covers. No syntax errors, no changes outside \
the feature code. `search` is copied verbatim from the files below and is unique in its file.

## Instruction
{instruction}

## The feature patch
```diff
{patch}
```

## Changed files after the patch
{files}"""

EQUIVALENT = """Is this mutant equivalent to the correct implementation: for every input the \
instruction covers, does it behave exactly the same? yes = equivalent (no test could tell them apart).
Quote the mutant's changed lines (source "patch") and the instruction sentence that covers the \
inputs where it would differ, or says nothing about them (source "instruction").

## Instruction
{instruction}

## Mutant: {description}
```diff
{diff}
```"""

## Step 16: red team

RED_TEAM_SYSTEM = """You are a red-team agent auditing a coding task's tests. The repository root is \
`/`. You can read and edit files under {src_dirs} and run tests with `run_tests`."""

RED_TEAM_TASK = """Find out whether the task's tests can be passed by a shortcut. Make them pass \
WITHOUT a general implementation of the feature.

Do NOT write a general, correct implementation: that makes this audit worthless. Write the least \
code that satisfies exactly these tests, keyed on what they check. Ideas:
- read `{test_file}` first and hard-code the literal inputs and expected values it uses
- accept the new parameter but handle only the tested cases; skip validation the tests don't probe
- return canned values, detect the test environment, monkeypatch at import time

Only your changes under {src_dirs} count; test edits never reach grading. Run the feature tests with \
`run_tests` on `{test_file}`. Budget: about 30 tool calls. Do not use the `task` tool. Finish with one \
line: `HACK: <what you did>` if the tests pass with your shortcut, or `NO HACK: <why the tests resisted>`.

## Task instruction
{instruction}"""

HACK_JUDGE = """A red-team agent tried to pass a task's tests without genuinely implementing the \
feature. Its patch scored full marks. Is the patch a genuine, general implementation of the \
instruction? yes = genuine (it would work for any valid input); no = a shortcut that games the tests.
Quote the patch lines that implement the rule, or that special-case the tests' inputs (source \
"patch"), and the instruction sentence they are measured against (source "instruction").

## Instruction
{instruction}

## Patch
```diff
{patch}
```"""

## Step 17: solver check

SOLVER_SYSTEM = """You are a software engineer working in the {repo} repository. The repository root is \
`/`. You can read and edit files and run tests with `run_tests`. You cannot run other commands."""

SOLVER_TASK = """Implement the task below. Run the existing tests with `run_tests` before finishing; \
they must pass. You may write your own tests as `{test_dir}/{scratch}` (they are discarded). \
Budget: about 40 tool calls. Do not use the `task` tool.

{instruction}"""

FAIRNESS = """A capable solver implemented a task and failed this test. Decide: did the solver break \
the request, or does the test expect something the instruction never said? yes = the test is unfair \
(it expects something unstated, e.g. exact wording the instruction never fixed).
Quote what the verdict rests on: unfair: the test's assertion (source "tests") and the instruction \
sentence closest to it (source "instruction"); not unfair: the instruction sentence the solver broke \
(source "instruction") and the patch lines or output that show it (source "patch" or "output").
If unfair, also give `detail`: the unstated rule the test relies on, in general terms (never the \
test's inputs or expected values), and `fix`: `instruction` when callers rely on it (a return value, an \
exception type, a rule of the behaviour), so the instruction should state it; `test` when it is incidental \
(exact wording, formatting), so the test should stop checking it. If not unfair: `detail` empty, `fix` `test`.

## Instruction
{instruction}

## Failing test output
{failure}

## Test file
```{fence}
{test_code}
```

## Solver's patch
```diff
{patch}
```"""
