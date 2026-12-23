"""The tool registry: which tools exist, which ones each phase may use, and argument validation."""

from __future__ import annotations

from typing import Any

from pydantic import ValidationError

from patchgate.domain.verdicts import ReasonCode
from patchgate.policy.paths import WritePhase
from patchgate.tools.base import Tool, ToolContext, ToolResult
from patchgate.tools.control import AskHuman, GitDiff, RequestTransition, SubmitPlan
from patchgate.tools.files import ReadFile, Search, WriteFile
from patchgate.tools.run_tests import RunTests

__all__ = ["PHASE_TOOLS", "ToolContext", "ToolRegistry", "ToolResult", "default_registry"]

_WORK = frozenset(
    {"read_file", "search", "write_file", "run_tests", "git_diff", "request_transition", "ask_human"}
)
PHASE_TOOLS: dict[WritePhase, frozenset[str]] = {
    WritePhase.PLAN: frozenset({"read_file", "search", "submit_plan", "ask_human"}),
    WritePhase.TESTS: _WORK,
    WritePhase.IMPLEMENT: _WORK,
}


class ToolRegistry:
    def __init__(self, tools: list[Tool]) -> None:
        self._tools = {tool.name: tool for tool in tools}

    def names(self) -> list[str]:
        return sorted(self._tools)

    def specs(self, allowed: frozenset[str]) -> list[dict[str, Any]]:
        return [
            {"name": t.name, "description": t.description, "input_schema": t.args_model.model_json_schema()}
            for name, t in sorted(self._tools.items())
            if name in allowed
        ]

    def call(self, name: str, raw_args: dict[str, Any], ctx: ToolContext) -> ToolResult:
        tool = self._tools.get(name)
        if tool is None or name not in PHASE_TOOLS[ctx.phase]:
            return ToolResult.denied(
                ReasonCode.TOOL_NOT_ALLOWED, f"tool {name!r} is not available in the {ctx.phase} step"
            )
        try:
            args = tool.args_model.model_validate(raw_args)
        except ValidationError as exc:
            return ToolResult.denied(
                ReasonCode.TOOL_BAD_ARGUMENTS, exc.errors(include_url=False).__repr__()[:500]
            )
        return tool.run(ctx, args)


def default_registry() -> ToolRegistry:
    return ToolRegistry(
        [
            ReadFile(),
            WriteFile(),
            Search(),
            RunTests(),
            GitDiff(),
            RequestTransition(),
            SubmitPlan(),
            AskHuman(),
        ]
    )
