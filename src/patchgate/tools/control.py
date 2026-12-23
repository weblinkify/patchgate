"""git_diff and the control tools. request_transition only *asks*: the harness decides."""

from __future__ import annotations

from typing import ClassVar, Literal

from pydantic import Field

from patchgate.domain.plan import Plan
from patchgate.policy.secrets import redact
from patchgate.tools import gitrepo
from patchgate.tools.base import Tool, ToolArgs, ToolContext, ToolResult


class NoArgs(ToolArgs):
    pass


class GitDiff(Tool):
    name: ClassVar[str] = "git_diff"
    description: ClassVar[str] = "Show your changes so far as a unified diff against the starting commit."
    args_model: ClassVar[type[ToolArgs]] = NoArgs

    def run(self, ctx: ToolContext, args: NoArgs) -> ToolResult:
        if ctx.base_ref is None:
            return ToolResult.error("no base commit for this run")
        text = gitrepo.diff(ctx.workspace, ctx.base_ref)
        return ToolResult(ok=True, output=redact(text, ctx.known_secrets)[:100_000] or "no changes")


class RequestTransitionArgs(ToolArgs):
    to: Literal["TESTS_WRITTEN", "IMPLEMENTED"]
    claim: str = Field(default="", max_length=2000)


class RequestTransition(Tool):
    name: ClassVar[str] = "request_transition"
    description: ClassVar[str] = (
        "Ask the harness to finish this step. The harness runs its own checks; your claim is recorded "
        "but not trusted."
    )
    args_model: ClassVar[type[ToolArgs]] = RequestTransitionArgs

    def run(self, ctx: ToolContext, args: RequestTransitionArgs) -> ToolResult:
        return ToolResult(
            ok=True,
            output="request recorded; the harness will check",
            data={"requested": args.to, "claim": args.claim},
        )


class SubmitPlanArgs(ToolArgs):
    model_config = ToolArgs.model_config | {"strict": False}

    plan: Plan


class SubmitPlan(Tool):
    name: ClassVar[str] = "submit_plan"
    description: ClassVar[str] = (
        "Submit your plan for human approval: summary, steps, files to change, new test files with the "
        "criteria each covers, and any existing test files you need to change with a reason."
    )
    args_model: ClassVar[type[ToolArgs]] = SubmitPlanArgs

    def run(self, ctx: ToolContext, args: SubmitPlanArgs) -> ToolResult:
        return ToolResult(
            ok=True, output="plan submitted for approval", data={"plan": args.plan.model_dump(mode="json")}
        )


class AskHumanArgs(ToolArgs):
    question: str = Field(min_length=1, max_length=2000)


class AskHuman(Tool):
    name: ClassVar[str] = "ask_human"
    description: ClassVar[str] = "Stop and ask a person when the spec is unclear. Do not guess."
    args_model: ClassVar[type[ToolArgs]] = AskHumanArgs

    def run(self, ctx: ToolContext, args: AskHumanArgs) -> ToolResult:
        return ToolResult(
            ok=True, output="question recorded; the run stops here", data={"question": args.question}
        )
