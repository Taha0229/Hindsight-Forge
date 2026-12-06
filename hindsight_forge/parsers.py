"""Structured outputs of the LLM steps. Free-form JSON travels as strings (`*_json`)."""

from pydantic import BaseModel, Field


class FactDraft(BaseModel):
    id: str = Field(description="F1, F2, ...")
    statement: str = Field(description="One atomic behaviour of the feature, in plain words")
    interface: str = Field(description="The public interface the agent must use, e.g. click.IntRange(min, max, step=...)")
    outcome: str = Field(description="The outcome in general form: everything the check asserts, without the test inputs")
    check_code: str = Field(description="Self-contained Python script that exercises the behaviour through the public interface and prints ONE JSON object of observations as its last stdout line")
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
