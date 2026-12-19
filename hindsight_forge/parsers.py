"""Structured outputs of the LLM steps. Free-form JSON travels as strings (`*_json`)."""

from typing import Literal

from pydantic import BaseModel, Field


class FactDraft(BaseModel):
    id: str = Field(description="F1, F2, ...")
    statement: str = Field(description="One atomic behaviour of the feature, in plain words")
    interface: str = Field(description="The public interface the agent must use, e.g. click.IntRange(min, max, step=...)")
    outcome: str = Field(description="The outcome in general form: everything the check asserts, without the test inputs")
    check_code: str = Field(description="Self-contained script that exercises the behaviour through the public interface and prints ONE JSON object of observations as its last stdout line")
    predicted_json: str = Field(description="JSON object: the observations you predict check_code prints on the changed repo (S1)")


class GoalSpec(BaseModel):
    slug: str = Field(description="kebab-case task name, 2-5 words, e.g. intrange-step")
    title: str = Field(description="One-line task title")
    facts: list[FactDraft]


class RevisedFacts(BaseModel):
    facts: list[FactDraft] = Field(description="Revised versions of the failing facts; omit a fact to drop it")


class DiversityVerdict(BaseModel):
    duplicate: bool
    duplicate_of: str = Field(description="slug of the accepted task it duplicates, or empty")
    reason: str


class TestFile(BaseModel):
    code: str = Field(description="The complete test file")


class UnstatedDetail(BaseModel):
    detail: str = Field(description="The unstated rule the test relies on, in general terms: "
                                    "never the test's inputs or expected values")
    fix: Literal["instruction", "test"] = Field(
        description="instruction: callers rely on it, so the instruction should state it; "
                    "test: incidental, so the test should stop checking it")
    reason: str


class TracedTest(BaseModel):
    test: str = Field(description="The test's name, exactly as listed")
    quotes: list[str] = Field(description="The instruction sentences that require what the test checks, "
                                          "each copied verbatim")
    unstated: list[UnstatedDetail] = Field(description="Details the test checks that no sentence states; "
                                                       "empty when every check is traced")


class TestTrace(BaseModel):
    tests: list[TracedTest]


class UpstreamVerdict(BaseModel):
    exists_upstream: bool
    evidence: str = Field(description="The commit or changelog entry, or why none matches")


class Mutant(BaseModel):
    description: str = Field(description="What is wrong in this version, in a few words")
    file: str = Field(description="Repository-relative path of the file to change")
    search: str = Field(description="Exact text in the current file, copied verbatim, unique in the file")
    replace: str = Field(description="The text to put in its place")


class MutantSet(BaseModel):
    mutants: list[Mutant]


class Verdict(BaseModel):
    yes: bool
    reason: str


class Quote(BaseModel):
    source: Literal["instruction", "tests", "patch", "output"] = Field(
        description="Where the text comes from, among the sections the prompt shows")
    text: str = Field(description="A line or sentence copied verbatim from that source")


class QuotedVerdict(BaseModel):
    yes: bool
    reason: str
    quotes: list[Quote] = Field(description="The lines the verdict rests on, each copied verbatim from its source")


class MisledVerdict(QuotedVerdict):
    detail: str = Field(description="If misled: the rule the instruction should state, in general terms "
                                    "(never test inputs or expected values); else empty")


class FairnessVerdict(QuotedVerdict):
    detail: str = Field(description="If unfair: the unstated rule the test relies on, in general terms "
                                    "(never test inputs or expected values); else empty")
    fix: Literal["instruction", "test"] = Field(
        description="instruction: callers rely on the rule, so the instruction should state it; "
                    "test: incidental, so the test should stop checking it")
