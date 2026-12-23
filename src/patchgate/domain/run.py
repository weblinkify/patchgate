"""The Run aggregate. Only the harness calls these methods; the agent can only *request* a move.

Approval is bound to the SHA-256 of the plan. If the plan changes, the approval is void.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Literal

from pydantic import BaseModel, Field

from patchgate.domain.budgets import BudgetUsage
from patchgate.domain.plan import Plan
from patchgate.domain.spec import Spec
from patchgate.domain.states import RunState, can_transition
from patchgate.domain.verdicts import ReasonCode


class InvalidTransitionError(RuntimeError):
    pass


class ApprovalError(RuntimeError):
    pass


def _now() -> datetime:
    return datetime.now(UTC)


class Approver(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    # "test" marks approvals made by automated tests and `make demo`, never by a person.
    kind: Literal["person", "test"]


class Approval(BaseModel):
    plan_sha: str
    approver: Approver
    at: datetime


class Rejection(BaseModel):
    plan_sha: str | None
    comment: str
    approver: Approver
    at: datetime


class Transition(BaseModel):
    frm: RunState
    to: RunState
    at: datetime
    note: str = ""


class Run(BaseModel):
    run_id: str
    spec: Spec
    spec_path: str
    state: RunState = RunState.SPEC_LOADED
    plan: Plan | None = None
    plan_sha: str | None = None
    approval: Approval | None = None
    rejections: list[Rejection] = Field(default_factory=list)
    history: list[Transition] = Field(default_factory=list)
    usage: BudgetUsage = Field(default_factory=BudgetUsage)
    end_reason: ReasonCode | None = None
    end_detail: str = ""
    baseline_tests: list[str] = Field(default_factory=list)
    new_tests: list[str] = Field(default_factory=list)

    @classmethod
    def start(cls, *, run_id: str, spec: Spec, spec_path: str) -> Run:
        return cls(run_id=run_id, spec=spec, spec_path=spec_path)

    def advance(self, to: RunState, note: str = "") -> None:
        if not can_transition(self.state, to):
            raise InvalidTransitionError(f"{self.state} -> {to} is not allowed")
        if (
            self.state is RunState.AWAITING_APPROVAL
            and to is RunState.TESTS_WRITTEN
            and not self.approval_valid()
        ):
            raise InvalidTransitionError("no valid approval for the current plan")
        self.history.append(Transition(frm=self.state, to=to, at=_now(), note=note))
        self.state = to

    def set_plan(self, plan: Plan) -> None:
        if self.state is RunState.SPEC_LOADED:
            self.advance(RunState.PLANNED)
        if self.state not in (RunState.PLANNED, RunState.AWAITING_APPROVAL):
            raise InvalidTransitionError(f"a plan can only be set before approval, not in {self.state}")
        self.plan = plan
        self.plan_sha = plan.sha256()
        self.approval = None

    def approval_valid(self) -> bool:
        return (
            self.approval is not None
            and self.plan is not None
            and self.plan_sha == self.plan.sha256()
            and self.approval.plan_sha == self.plan_sha
        )

    def approve(self, plan_sha: str, approver: Approver) -> None:
        if self.state is not RunState.AWAITING_APPROVAL:
            raise ApprovalError(f"run is {self.state}, approval needs AWAITING_APPROVAL")
        if self.plan is None or plan_sha != self.plan_sha or plan_sha != self.plan.sha256():
            raise ApprovalError("plan hash does not match the saved plan; read the plan again")
        self.approval = Approval(plan_sha=plan_sha, approver=approver, at=_now())

    def reject(self, comment: str, approver: Approver, *, end_run: bool = False) -> None:
        if self.state is not RunState.AWAITING_APPROVAL:
            raise ApprovalError(f"run is {self.state}, rejection needs AWAITING_APPROVAL")
        self.rejections.append(
            Rejection(plan_sha=self.plan_sha, comment=comment, approver=approver, at=_now())
        )
        self.approval = None
        if end_run:
            self.end_reason = ReasonCode.PLAN_REJECTED
            self.end_detail = comment
            self.advance(RunState.FAILED, note="plan rejected")
            return
        self.plan = None
        self.plan_sha = None
        self.advance(RunState.PLANNED, note="plan rejected")

    def block(self, reason: ReasonCode, detail: str) -> None:
        self.end_reason = reason
        self.end_detail = detail
        self.advance(RunState.BLOCKED, note=reason.value)

    def fail(self, reason: ReasonCode, detail: str) -> None:
        self.end_reason = reason
        self.end_detail = detail
        self.advance(RunState.FAILED, note=reason.value)
