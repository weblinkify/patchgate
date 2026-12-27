"""The rulebook must describe what the code does: every code listed, every link real, and every
`effect` compared with a run that actually ends (or continues) for that reason."""

import importlib
import json
import re
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from patchgate.agent.loop import AgentLoop
from patchgate.audit.log import AuditLog
from patchgate.domain.budgets import BudgetLimits, BudgetUsage
from patchgate.domain.run import Approver
from patchgate.domain.states import RunState
from patchgate.domain.verdicts import ReasonCode
from patchgate.export.model import AlwaysOn, Rule
from patchgate.export.rules import ALWAYS_ON, GROUPS, RULEBOOK, export_rules
from patchgate.gates.checks import evaluate_criteria, evaluate_tests
from patchgate.models.protocol import Message, ModelTurn, ToolCall
from patchgate.policy.paths import WritePhase
from patchgate.tools.base import ToolResult
from patchgate.workflows.spec_to_pr import SpecToPr
from patchgate.workflows.store import RunMeta, RunRecord, RunStore
from tests.unit.factories import make_run
from tests.unit.test_gates import BASELINE, FAIL, NEW, ev, r
from tests.unit.test_states import _to_awaiting

ROOT = Path(__file__).resolve().parents[2]
ENTRIES: list[Rule | AlwaysOn] = [*RULEBOOK.values(), *ALWAYS_ON]
IDS = [e.code if isinstance(e, Rule) else e.id for e in ENTRIES]


def test_every_reason_code_has_exactly_one_entry() -> None:
    assert set(RULEBOOK) == set(ReasonCode)
    assert len(export_rules().rules) == len(ReasonCode)


def test_every_rule_is_in_a_known_group_and_no_group_is_empty() -> None:
    assert {r.group for r in RULEBOOK.values()} == {g.name for g in GROUPS}


@pytest.mark.parametrize("entry", ENTRIES, ids=IDS)
def test_no_text_is_empty(entry: Rule | AlwaysOn) -> None:
    for name, value in entry.model_dump().items():
        if isinstance(value, str):
            assert value.strip(), name


@pytest.mark.parametrize("entry", ENTRIES, ids=IDS)
def test_enforcing_function_exists(entry: Rule | AlwaysOn) -> None:
    ref = entry.enforced_in
    assert (ROOT / ref.path).is_file()
    target: Any = importlib.import_module(ref.path.removeprefix("src/").removesuffix(".py").replace("/", "."))
    for part in ref.name.split("."):
        target = getattr(target, part)
    assert callable(target)


@pytest.mark.parametrize("entry", ENTRIES, ids=IDS)
def test_linked_tests_exist(entry: Rule | AlwaysOn) -> None:
    for ref in entry.tests:
        source = (ROOT / ref.path).read_text()
        assert re.search(rf"^def {re.escape(ref.name)}\(", source, re.M), f"{ref.path}::{ref.name} not found"


def test_limits_show_the_real_defaults() -> None:
    limits = BudgetLimits()
    assert f" {limits.turns} turns" in RULEBOOK[ReasonCode.BUDGET_TURNS].rule
    assert f" {limits.tokens:,} tokens" in RULEBOOK[ReasonCode.BUDGET_TOKENS].rule
    assert f"${limits.cost_usd:.2f}" in RULEBOOK[ReasonCode.BUDGET_COST].rule
    assert f" {limits.seconds // 60} minutes" in RULEBOOK[ReasonCode.BUDGET_TIME].rule
    assert f" {limits.diff_lines} added" in RULEBOOK[ReasonCode.BUDGET_DIFF].rule
    assert f"{SpecToPr.coverage_min:.0%}" in RULEBOOK[ReasonCode.GATE_COVERAGE].rule


# ---- effect: compared with real behaviour ----


class _Provider:
    provider = "scripted"
    model = "test"

    def __init__(self) -> None:
        self.turns = 0

    def next_turn(self, **_: Any) -> ModelTurn:
        self.turns += 1
        calls = [ToolCall(id="1", name="any_tool", args={})] if self.turns == 1 else []
        return ModelTurn(tool_calls=calls)


class _DenyingRegistry:
    def __init__(self, reason: ReasonCode) -> None:
        self.reason = reason

    def specs(self, _allowed: frozenset[str]) -> list[dict[str, Any]]:
        return []

    def call(self, *_: Any) -> ToolResult:
        return ToolResult.denied(self.reason, "no")


# Every reason a tool can return to the agent loop.
TOOL_DENIALS = [
    ReasonCode.PROTECTED_FILE,
    ReasonCode.PATH_ESCAPES_WORKSPACE,
    ReasonCode.PATH_OUTSIDE_SCOPE,
    ReasonCode.TEST_EDITED,
    ReasonCode.SECRET_DETECTED,
    ReasonCode.COMMAND_NOT_ALLOWED,
    ReasonCode.TOOL_NOT_ALLOWED,
    ReasonCode.TOOL_BAD_ARGUMENTS,
]


@pytest.mark.parametrize("reason", TOOL_DENIALS)
def test_a_denied_tool_call_stops_or_continues_as_the_rulebook_says(tmp_path: Path, reason: ReasonCode) -> None:
    provider = _Provider()
    loop = AgentLoop(
        provider=provider,
        registry=_DenyingRegistry(reason),  # type: ignore[arg-type]
        audit=AuditLog(tmp_path / "audit.jsonl"),
        limits=BudgetLimits(),
        usage=BudgetUsage(),
    )
    ctx: Any = SimpleNamespace(phase=WritePhase.IMPLEMENT, known_secrets=[], base_ref=None)
    outcome = loop.run_phase(phase_key="implement", ctx=ctx, first=Message(role="user", text="go"))
    if RULEBOOK[reason].effect == "continues":
        assert provider.turns == 2  # the agent got another turn after the error
        assert outcome.reason is not reason
    else:
        assert (outcome.kind, outcome.reason, provider.turns) == ("blocked", reason, 1)


@pytest.mark.parametrize("reason", [r for r in ReasonCode if RULEBOOK[r].effect != "continues"])
def test_a_run_that_ends_gets_the_state_the_rulebook_says(tmp_path: Path, reason: ReasonCode) -> None:
    run = _to_awaiting(make_run())
    if reason is ReasonCode.PLAN_REJECTED:
        run.reject("no", Approver(name="dana", kind="person"), end_run=True)
    else:
        flow = SpecToPr(store=RunStore(tmp_path), sandbox=None, provider_factory=None)  # type: ignore[arg-type]
        flow._end(RunRecord(run=run, meta=RunMeta(source_repo="", provider="scripted", model="m")), reason, "x")
    assert run.end_reason is reason
    assert run.state is (RunState.BLOCKED if RULEBOOK[reason].effect == "blocked" else RunState.FAILED)
    assert run.state.value in RULEBOOK[reason].on_break


def test_a_criterion_without_a_passing_test_ends_the_run_as_gate_tests() -> None:
    """The tests gate comes first and fails on the same failing test, so the run ends with its reason."""
    evidence = ev([r("Ns.Old.One"), r("Ns.Old.Two"), r("Ns.New.A", FAIL), r("Ns.New.B")], exit_code=1)
    assert evaluate_criteria(["AC-001", "AC-002"], NEW, evidence).reason is ReasonCode.CRITERION_NOT_PASSING
    assert evaluate_tests(evidence, BASELINE, NEW).reason is ReasonCode.GATE_TESTS
    assert "ends with GATE_TESTS" in RULEBOOK[ReasonCode.CRITERION_NOT_PASSING].on_break


def test_viewer_rules_are_up_to_date() -> None:
    committed = json.loads((ROOT / "web/public/data/rules.json").read_text())
    assert committed == export_rules().model_dump(mode="json"), "run: make rules"
