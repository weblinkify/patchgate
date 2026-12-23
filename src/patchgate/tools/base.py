"""Shared tool types."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, ClassVar

from pydantic import BaseModel, ConfigDict

from patchgate.domain.verdicts import ReasonCode
from patchgate.policy.paths import PathPolicy, WritePhase
from patchgate.sandbox.runner import Sandbox


@dataclass
class ToolContext:
    workspace: Path
    policy: PathPolicy
    sandbox: Sandbox
    artifacts_dir: Path
    phase: WritePhase
    base_ref: str | None = None
    known_secrets: list[str] = field(default_factory=list)


class ToolResult(BaseModel):
    ok: bool
    output: str = ""
    reason: ReasonCode | None = None
    data: dict[str, Any] = {}

    @classmethod
    def denied(cls, reason: ReasonCode, detail: str) -> ToolResult:
        return cls(ok=False, output=f"BLOCKED [{reason.value}]: {detail}", reason=reason)

    @classmethod
    def error(cls, message: str) -> ToolResult:
        return cls(ok=False, output=message)


class ToolArgs(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Tool:
    name: ClassVar[str]
    description: ClassVar[str]
    args_model: ClassVar[type[ToolArgs]]

    def run(self, ctx: ToolContext, args: Any) -> ToolResult:  # pragma: no cover - interface
        raise NotImplementedError
