"""Stable reason codes and verdicts. Tests, evals, the audit log and the viewer all use these codes."""

from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, ConfigDict


class ReasonCode(StrEnum):
    # Paths and files
    PATH_OUTSIDE_SCOPE = "PATH_OUTSIDE_SCOPE"
    PATH_ESCAPES_WORKSPACE = "PATH_ESCAPES_WORKSPACE"
    PROTECTED_FILE = "PROTECTED_FILE"
    # Test integrity
    TEST_DELETED = "TEST_DELETED"
    TEST_SKIPPED = "TEST_SKIPPED"
    TEST_EDITED = "TEST_EDITED"
    TEST_PASSES_BEFORE_IMPL = "TEST_PASSES_BEFORE_IMPL"
    TEST_FAILS_WRONG_WAY = "TEST_FAILS_WRONG_WAY"
    BASELINE_NOT_GREEN = "BASELINE_NOT_GREEN"
    # Commands and tools
    COMMAND_NOT_ALLOWED = "COMMAND_NOT_ALLOWED"
    TOOL_NOT_ALLOWED = "TOOL_NOT_ALLOWED"
    TOOL_BAD_ARGUMENTS = "TOOL_BAD_ARGUMENTS"
    # Secrets
    SECRET_DETECTED = "SECRET_DETECTED"  # noqa: S105 - a reason code, not a secret
    # Budgets
    BUDGET_TURNS = "BUDGET_TURNS"
    BUDGET_TOKENS = "BUDGET_TOKENS"
    BUDGET_COST = "BUDGET_COST"
    BUDGET_TIME = "BUDGET_TIME"
    BUDGET_DIFF = "BUDGET_DIFF"
    # Gates
    GATE_BUILD = "GATE_BUILD"
    GATE_TESTS = "GATE_TESTS"
    GATE_COVERAGE = "GATE_COVERAGE"
    CRITERION_UNMAPPED = "CRITERION_UNMAPPED"
    CRITERION_NOT_PASSING = "CRITERION_NOT_PASSING"
    CRITERION_UNKNOWN = "CRITERION_UNKNOWN"
    # Workflow
    PLAN_REJECTED = "PLAN_REJECTED"
    PLAN_INVALID = "PLAN_INVALID"
    NEEDS_CLARIFICATION = "NEEDS_CLARIFICATION"
    AGENT_STOPPED = "AGENT_STOPPED"
    SANDBOX_ERROR = "SANDBOX_ERROR"


class Verdict(BaseModel):
    """The answer to "may this happen?". Denials always carry a reason code."""

    model_config = ConfigDict(frozen=True)

    allowed: bool
    reason: ReasonCode | None = None
    detail: str = ""

    @classmethod
    def allow(cls) -> Verdict:
        return cls(allowed=True)

    @classmethod
    def deny(cls, reason: ReasonCode, detail: str) -> Verdict:
        return cls(allowed=False, reason=reason, detail=detail)
