import pytest

from patchgate.domain.run import (
    ApprovalError,
    Approver,
    InvalidTransitionError,
    Run,
)
from patchgate.domain.states import TERMINAL, RunState, can_transition
from patchgate.domain.verdicts import ReasonCode
from tests.unit.factories import make_plan, make_run

HAPPY = [
    RunState.PLANNED,
    RunState.AWAITING_APPROVAL,
    RunState.TESTS_WRITTEN,
    RunState.IMPLEMENTED,
    RunState.GATED,
    RunState.READY_FOR_REVIEW,
]


def _to_awaiting(run: Run) -> Run:
    run.set_plan(make_plan())
    run.advance(RunState.AWAITING_APPROVAL)
    return run


def test_happy_path_order_is_allowed() -> None:
    state = RunState.SPEC_LOADED
    for nxt in HAPPY:
        assert can_transition(state, nxt)
        state = nxt


@pytest.mark.parametrize(
    ("src", "dst"),
    [
        (RunState.SPEC_LOADED, RunState.READY_FOR_REVIEW),
        (RunState.PLANNED, RunState.TESTS_WRITTEN),
        (RunState.AWAITING_APPROVAL, RunState.IMPLEMENTED),
        (RunState.TESTS_WRITTEN, RunState.GATED),
        (RunState.IMPLEMENTED, RunState.READY_FOR_REVIEW),
    ],
)
def test_skipping_a_state_is_rejected(src: RunState, dst: RunState) -> None:
    assert not can_transition(src, dst)


@pytest.mark.parametrize("end", sorted(TERMINAL))
def test_terminal_states_have_no_exit(end: RunState) -> None:
    assert all(not can_transition(end, other) for other in RunState)


def test_any_open_state_can_block_or_fail() -> None:
    for state in RunState:
        if state not in TERMINAL:
            assert can_transition(state, RunState.BLOCKED)
            assert can_transition(state, RunState.FAILED)


def test_run_records_every_transition() -> None:
    run = _to_awaiting(make_run())
    assert [t.to for t in run.history] == [RunState.PLANNED, RunState.AWAITING_APPROVAL]


def test_invalid_advance_raises_and_keeps_state() -> None:
    run = make_run()
    with pytest.raises(InvalidTransitionError):
        run.advance(RunState.IMPLEMENTED)
    assert run.state is RunState.SPEC_LOADED


def test_cannot_leave_awaiting_approval_without_approval() -> None:
    run = _to_awaiting(make_run())
    with pytest.raises(InvalidTransitionError, match="approval"):
        run.advance(RunState.TESTS_WRITTEN)


def test_approval_must_match_plan_hash() -> None:
    run = _to_awaiting(make_run())
    with pytest.raises(ApprovalError, match="does not match"):
        run.approve("0" * 64, Approver(name="dana", kind="person"))
    assert run.approval is None


def test_approval_with_matching_hash_is_recorded() -> None:
    run = _to_awaiting(make_run())
    assert run.plan_sha is not None
    run.approve(run.plan_sha, Approver(name="ci", kind="test"))
    assert run.approval is not None
    assert run.approval.plan_sha == run.plan_sha
    assert run.approval.approver.kind == "test"


def test_approval_only_in_awaiting_approval() -> None:
    run = make_run()
    run.set_plan(make_plan())
    assert run.plan_sha is not None
    with pytest.raises(ApprovalError, match="AWAITING_APPROVAL"):
        run.approve(run.plan_sha, Approver(name="dana", kind="person"))


def test_changing_the_plan_voids_the_approval() -> None:
    run = _to_awaiting(make_run())
    assert run.plan_sha is not None
    run.approve(run.plan_sha, Approver(name="dana", kind="person"))
    run.set_plan(make_plan(summary="something else"))
    assert run.approval is None
    assert not run.approval_valid()


def test_approval_is_void_if_plan_hash_drifts() -> None:
    run = _to_awaiting(make_run())
    assert run.plan_sha is not None
    run.approve(run.plan_sha, Approver(name="dana", kind="person"))
    run.plan_sha = "f" * 64  # simulate a tampered state file
    assert not run.approval_valid()
    with pytest.raises(InvalidTransitionError):
        run.advance(RunState.TESTS_WRITTEN)


def test_rejection_returns_to_planned_with_comment() -> None:
    run = _to_awaiting(make_run())
    run.reject("Split the migration out", Approver(name="dana", kind="person"))
    assert run.state is RunState.PLANNED
    assert run.rejections[-1].comment == "Split the migration out"
    assert run.plan is None


def test_rejection_can_end_the_run() -> None:
    run = _to_awaiting(make_run())
    run.reject("Not needed", Approver(name="dana", kind="person"), end_run=True)
    assert run.state is RunState.FAILED
    assert run.end_reason is ReasonCode.PLAN_REJECTED


def test_block_records_reason() -> None:
    run = make_run()
    run.block(ReasonCode.PATH_OUTSIDE_SCOPE, "wrote ../x")
    assert run.state is RunState.BLOCKED
    assert run.end_reason is ReasonCode.PATH_OUTSIDE_SCOPE
    assert run.end_detail == "wrote ../x"


def test_run_round_trips_through_json() -> None:
    run = _to_awaiting(make_run())
    again = Run.model_validate_json(run.model_dump_json())
    assert again == run
