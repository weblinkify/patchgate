import pytest

from patchgate.domain.budgets import BudgetLimits, BudgetUsage, check_budget
from patchgate.domain.verdicts import ReasonCode


def test_defaults_match_the_spec() -> None:
    limits = BudgetLimits()
    assert (limits.turns, limits.tokens, limits.cost_usd, limits.seconds, limits.diff_lines) == (
        40,
        1_000_000,
        2.0,
        900,
        400,
    )


def test_within_budget_is_none() -> None:
    assert check_budget(BudgetLimits(), BudgetUsage()) is None


@pytest.mark.parametrize(
    ("usage", "reason"),
    [
        (BudgetUsage(turns=40), ReasonCode.BUDGET_TURNS),
        (
            BudgetUsage(input_tokens=900_000, cached_input_tokens=50_000, output_tokens=50_000),
            ReasonCode.BUDGET_TOKENS,
        ),
        (BudgetUsage(cost_usd=2.0), ReasonCode.BUDGET_COST),
        (BudgetUsage(seconds=900.0), ReasonCode.BUDGET_TIME),
        (BudgetUsage(diff_lines=401), ReasonCode.BUDGET_DIFF),
    ],
)
def test_each_limit_stops_the_run(usage: BudgetUsage, reason: ReasonCode) -> None:
    assert check_budget(BudgetLimits(), usage) is reason


def test_cached_tokens_count_towards_the_total() -> None:
    usage = BudgetUsage(input_tokens=10, cached_input_tokens=5, output_tokens=1)
    assert usage.total_tokens == 16


def test_usage_adds_up() -> None:
    usage = BudgetUsage()
    usage.add_turn(input_tokens=100, cached_input_tokens=20, output_tokens=10, cost_usd=0.01)
    usage.add_turn(input_tokens=100, cached_input_tokens=0, output_tokens=10, cost_usd=0.01)
    assert usage.turns == 2
    assert usage.total_tokens == 240
    assert usage.cost_usd == pytest.approx(0.02)


def test_limits_must_be_positive() -> None:
    with pytest.raises(ValueError, match="greater than 0"):
        BudgetLimits(turns=0)
