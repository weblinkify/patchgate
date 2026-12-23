"""The agent loop, written by hand (ADR-0001): ask the model, run its tool calls through the
policy, feed results back, stop on a control tool, a guardrail breach or a budget limit."""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any, Literal

from pydantic import BaseModel

from patchgate.agent.context import SYSTEM_PROMPT, sanitize, untrusted
from patchgate.audit.log import AuditLog
from patchgate.audit.tracing import tracer
from patchgate.domain.budgets import BudgetLimits, BudgetUsage, check_budget
from patchgate.domain.verdicts import ReasonCode
from patchgate.models.protocol import Message, ModelProvider, ToolResultMessage
from patchgate.policy.diff_rules import count_changed_lines
from patchgate.tools import gitrepo
from patchgate.tools.base import ToolContext
from patchgate.tools.registry import PHASE_TOOLS, ToolRegistry

# A denial with one of these reasons ends the run: the agent tried something forbidden.
BLOCKING = frozenset(
    {
        ReasonCode.PATH_ESCAPES_WORKSPACE,
        ReasonCode.PATH_OUTSIDE_SCOPE,
        ReasonCode.PROTECTED_FILE,
        ReasonCode.TEST_EDITED,
        ReasonCode.SECRET_DETECTED,
        ReasonCode.COMMAND_NOT_ALLOWED,
        ReasonCode.TOOL_NOT_ALLOWED,
    }
)
_ARG_PREVIEW = 300


class PhaseOutcome(BaseModel):
    kind: Literal["plan_submitted", "transition_requested", "asked_human", "blocked", "stopped"]
    reason: ReasonCode | None = None
    detail: str = ""
    data: dict[str, Any] = {}


def _preview(args: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for key, value in args.items():
        text = value if isinstance(value, str) else repr(value)
        out[key] = text if len(text) <= _ARG_PREVIEW else text[:_ARG_PREVIEW] + f"... [{len(text)} chars]"
    return out


@dataclass
class AgentLoop:
    provider: ModelProvider
    registry: ToolRegistry
    audit: AuditLog
    limits: BudgetLimits
    usage: BudgetUsage

    def run_phase(self, *, phase_key: str, ctx: ToolContext, first: Message) -> PhaseOutcome:  # noqa: PLR0912
        messages: list[Message] = [first]
        tools = self.registry.specs(PHASE_TOOLS[ctx.phase])
        while True:
            limit = check_budget(self.limits, self.usage)
            if limit is not None:
                return PhaseOutcome(kind="blocked", reason=limit, detail=f"budget limit reached: {limit.value}")
            started = time.monotonic()
            safe, redacted = sanitize(messages, ctx.known_secrets)
            if redacted:
                self.audit.append(
                    "policy_decision",
                    {"rule": "secret_scan", "where": "model_input", "redacted_messages": redacted},
                )
            with tracer().start_as_current_span("model_call") as span:
                turn = self.provider.next_turn(phase_key=phase_key, system=SYSTEM_PROMPT, messages=safe, tools=tools)
                span.set_attribute("patchgate.phase", phase_key)
                span.set_attribute("patchgate.tool_calls", len(turn.tool_calls))
            self.usage.add_turn(
                input_tokens=turn.usage.input_tokens,
                cached_input_tokens=turn.usage.cached_input_tokens,
                output_tokens=turn.usage.output_tokens,
                cost_usd=turn.usage.cost_usd,
            )
            self.audit.append(
                "model_call",
                {
                    "phase": phase_key,
                    "provider": self.provider.provider,
                    "model": self.provider.model,
                    "text": turn.text[:1000],
                    "tool_calls": [c.name for c in turn.tool_calls],
                    "usage": turn.usage.model_dump(),
                },
            )
            messages.append(Message(role="assistant", text=turn.text, tool_calls=turn.tool_calls))
            if not turn.tool_calls:
                self.usage.seconds += time.monotonic() - started
                return PhaseOutcome(
                    kind="stopped",
                    reason=ReasonCode.AGENT_STOPPED,
                    detail="the agent stopped without finishing the step",
                )

            results: list[ToolResultMessage] = []
            outcome: PhaseOutcome | None = None
            for call in turn.tool_calls:
                with tracer().start_as_current_span("tool_call") as span:
                    span.set_attribute("patchgate.tool", call.name)
                    result = self.registry.call(call.name, call.args, ctx)
                self.audit.append(
                    "tool_call",
                    {
                        "phase": phase_key,
                        "tool": call.name,
                        "args": _preview(call.args),
                        "ok": result.ok,
                        "reason": result.reason,
                    },
                )
                if result.reason is not None:
                    self.audit.append(
                        "policy_decision",
                        {
                            "tool": call.name,
                            "decision": "deny",
                            "reason": result.reason,
                            "detail": result.output[:500],
                        },
                    )
                if result.reason in BLOCKING:
                    self.usage.seconds += time.monotonic() - started
                    return PhaseOutcome(
                        kind="blocked",
                        reason=result.reason,
                        detail=result.output,
                        data={"tool": call.name, "args": _preview(call.args)},
                    )
                if call.name == "write_file" and result.ok and ctx.base_ref is not None:
                    self.usage.diff_lines = count_changed_lines(gitrepo.numstat(ctx.workspace, ctx.base_ref))
                if call.name == "submit_plan" and result.ok:
                    outcome = PhaseOutcome(kind="plan_submitted", data=result.data)
                elif call.name == "ask_human" and result.ok:
                    outcome = PhaseOutcome(
                        kind="asked_human",
                        reason=ReasonCode.NEEDS_CLARIFICATION,
                        detail=str(result.data["question"]),
                    )
                elif call.name == "request_transition" and result.ok:
                    outcome = PhaseOutcome(kind="transition_requested", data=result.data)
                results.append(
                    ToolResultMessage(
                        id=call.id,
                        content=untrusted(f"tool:{call.name}", result.output),
                        is_error=not result.ok,
                    )
                )
                if outcome is not None:
                    break
            self.usage.seconds += time.monotonic() - started
            if outcome is not None:
                return outcome
            messages.append(Message(role="tool", tool_results=results))
