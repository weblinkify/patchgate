"""The ModelProvider protocol. The agent loop only knows this interface."""

from __future__ import annotations

from typing import Any, Literal, Protocol

from pydantic import BaseModel, Field


class ToolCall(BaseModel):
    id: str
    name: str
    args: dict[str, Any] = Field(default_factory=dict)


class Usage(BaseModel):
    input_tokens: int = 0
    cached_input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float = 0.0
    estimated: bool = False  # scripted turns estimate tokens; real providers report them


class ModelTurn(BaseModel):
    text: str = ""
    tool_calls: list[ToolCall] = Field(default_factory=list)
    usage: Usage = Field(default_factory=Usage)


class ToolResultMessage(BaseModel):
    id: str
    content: str
    is_error: bool = False


class Message(BaseModel):
    role: Literal["user", "assistant", "tool"]
    text: str = ""
    tool_calls: list[ToolCall] = Field(default_factory=list)
    tool_results: list[ToolResultMessage] = Field(default_factory=list)


class ModelProvider(Protocol):
    provider: str
    model: str

    def next_turn(
        self, *, phase_key: str, system: str, messages: list[Message], tools: list[dict[str, Any]]
    ) -> ModelTurn: ...


def estimate_tokens(text: str) -> int:
    return max(1, len(text) // 4)
