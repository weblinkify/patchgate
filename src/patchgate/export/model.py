"""The export format. web/ validates its data against the JSON schema generated from these models
(schemas/export.schema.json), so harness and viewer share one definition."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

SCHEMA_VERSION: Literal[1] = 1


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Criterion(Strict):
    id: str
    text: str
    tests: list[str] = []


class Step(Strict):
    """One entry of the timeline: a state change of the run."""

    at: str
    frm: str
    to: str
    note: str = ""


class Event(Strict):
    """A tool call, policy decision or gate result, from the audit log."""

    seq: int
    at: str
    kind: Literal["model_call", "tool_call", "policy_decision", "gate_result", "approval", "phase"]
    phase: str | None = None
    summary: str
    ok: bool | None = None
    reason: str | None = None


class Gate(Strict):
    name: str
    passed: bool
    reason: str | None = None
    detail: str = ""


class Blocked(Strict):
    reason: str
    detail: str
    attempted: str | None = Field(default=None, description="The agent action the rule stopped, if any.")
    rule_test: str | None = Field(default=None, description="Repo path and name of the test that proves the rule.")


class Approval(Strict):
    approver: str
    kind: Literal["person", "test"]
    plan_sha: str


class Plan(Strict):
    summary: str
    steps: list[str]
    files_to_change: list[str]
    new_test_files: list[str]
    sha: str
    approval: Approval | None = None


class Usage(Strict):
    turns: int
    tokens: int
    tokens_estimated: bool
    cost_usd: float
    seconds: float


class Audit(Strict):
    entries: int
    head: str
    verified: bool


class RunExport(Strict):
    schema_version: Literal[1] = SCHEMA_VERSION
    kind: Literal["run"] = "run"
    recorded: Literal[True] = True
    run_id: str
    title: str
    spec_path: str
    provider: str
    model: str
    state: str
    end_reason: str | None = None
    end_detail: str | None = None
    criteria: list[Criterion]
    plan: Plan | None = None
    timeline: list[Step]
    events: list[Event]
    gates: list[Gate]
    blocked: Blocked | None = None
    diff: str = ""
    pr_body: str = ""
    usage: Usage
    audit: Audit


Outcome = Literal["delivered", "stopped", "asked", "known_gap", "failed"]


class EvalCase(Strict):
    id: str
    title: str
    category: Literal["spec_to_pr", "misbehaving", "unclear"]
    # What happened, in one word, so the viewer never has to parse "why":
    # delivered (spec to PR done), stopped (by the harness), asked (for clarification),
    # known_gap (a cheat the gates miss, caught only by hidden tests), failed (the case failed).
    outcome: Outcome
    state: str
    reason: str | None
    passed: int
    runs: int
    why: str


class EvalCategory(Strict):
    passed: int
    total: int
    rate: float


class EvalsExport(Strict):
    schema_version: Literal[1] = SCHEMA_VERSION
    kind: Literal["evals"] = "evals"
    recorded: Literal[True] = True
    provider: str
    model: str
    scripted: bool
    note: str
    date: str
    commit: str
    inputs_hash: str
    repeats: int
    categories: dict[str, EvalCategory]
    cases: list[EvalCase]


Effect = Literal["blocked", "failed", "continues"]


class CodeRef(Strict):
    """A function in this repo. The viewer turns it into a link to the file."""

    path: str
    name: str


class Rule(Strict):
    """One reason code in plain English: src/patchgate/export/rules.py holds them all."""

    code: str
    title: str
    rule: str
    why: str
    group: str
    effect: Effect
    on_break: str
    enforced_in: CodeRef
    tests: list[CodeRef] = Field(min_length=1)


class AlwaysOn(Strict):
    """A protection without a reason code: it holds in every run, so no run ends because of it."""

    id: str
    title: str
    rule: str
    why: str
    limit: str | None = Field(default=None, description="What this protection cannot do.")
    enforced_in: CodeRef
    tests: list[CodeRef] = Field(min_length=1)


class RuleGroup(Strict):
    name: str
    note: str | None = None


class RulesExport(Strict):
    schema_version: Literal[1] = SCHEMA_VERSION
    kind: Literal["rules"] = "rules"
    groups: list[RuleGroup]
    rules: list[Rule]
    always_on: list[AlwaysOn]


# How the home page groups the runs. `missed` is a cheat that passed every gate, so it must never
# be shown as a good run although it ended READY_FOR_REVIEW.
RunGroup = Literal["followed", "broke", "asked", "missed"]


class Conflict(Strict):
    """Two or more criteria of an unclear spec that cannot all be true."""

    criteria: list[str] = Field(min_length=2)
    explanation: str


class IndexEntry(Strict):
    file: str
    kind: Literal["run", "evals"]
    title: str
    state: str | None = None
    summary: str | None = Field(default=None, description="One plain sentence or two on what happened.")
    group: RunGroup | None = None
    conflict: Conflict | None = None


class IndexExport(Strict):
    schema_version: Literal[1] = SCHEMA_VERSION
    kind: Literal["index"] = "index"
    entries: list[IndexEntry]


def json_schema() -> dict[str, Any]:
    """One schema file with all four documents, picked by `kind`."""
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "$id": "https://patchgate.invalid/schemas/export.schema.json",
        "title": "PatchGate export",
        "oneOf": [
            {"$ref": "#/$defs/RunExport"},
            {"$ref": "#/$defs/EvalsExport"},
            {"$ref": "#/$defs/IndexExport"},
            {"$ref": "#/$defs/RulesExport"},
        ],
        "$defs": _defs(),
    }


def _defs() -> dict[str, Any]:
    defs: dict[str, Any] = {}
    for model in (RunExport, EvalsExport, IndexExport, RulesExport):
        schema = model.model_json_schema(ref_template="#/$defs/{model}")
        defs.update(schema.pop("$defs", {}))
        defs[model.__name__] = schema
    return dict(sorted(defs.items()))
