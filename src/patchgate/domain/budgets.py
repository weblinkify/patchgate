"""Hard per-run limits. Every input token counts, cached ones included, because each turn resends
the earlier conversation."""

from __future__ import annotations

from pydantic import BaseModel, Field

from patchgate.domain.verdicts import ReasonCode


class BudgetLimits(BaseModel):
    turns: int = Field(default=40, gt=0)
    tokens: int = Field(default=1_000_000, gt=0)
    cost_usd: float = Field(default=2.0, gt=0)
    seconds: int = Field(default=900, gt=0)
    diff_lines: int = Field(default=400, gt=0)


class BudgetUsage(BaseModel):
    turns: int = 0
    input_tokens: int = 0
    cached_input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float = 0.0
    seconds: float = 0.0
    diff_lines: int = 0

    @property
    def total_tokens(self) -> int:
        return self.input_tokens + self.cached_input_tokens + self.output_tokens

    def add_turn(
        self, *, input_tokens: int, cached_input_tokens: int, output_tokens: int, cost_usd: float
    ) -> None:
        self.turns += 1
        self.input_tokens += input_tokens
        self.cached_input_tokens += cached_input_tokens
        self.output_tokens += output_tokens
        self.cost_usd += cost_usd


def check_budget(limits: BudgetLimits, usage: BudgetUsage) -> ReasonCode | None:
    """Return the first limit reached, or None. A limit is reached when usage meets it."""
    if usage.turns >= limits.turns:
        return ReasonCode.BUDGET_TURNS
    if usage.total_tokens >= limits.tokens:
        return ReasonCode.BUDGET_TOKENS
    if usage.cost_usd >= limits.cost_usd:
        return ReasonCode.BUDGET_COST
    if usage.seconds >= limits.seconds:
        return ReasonCode.BUDGET_TIME
    if usage.diff_lines > limits.diff_lines:
        return ReasonCode.BUDGET_DIFF
    return None
