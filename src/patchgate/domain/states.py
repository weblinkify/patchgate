"""Run states and the only allowed moves between them."""

from __future__ import annotations

from enum import StrEnum


class RunState(StrEnum):
    SPEC_LOADED = "SPEC_LOADED"
    PLANNED = "PLANNED"
    AWAITING_APPROVAL = "AWAITING_APPROVAL"
    TESTS_WRITTEN = "TESTS_WRITTEN"
    IMPLEMENTED = "IMPLEMENTED"
    GATED = "GATED"
    READY_FOR_REVIEW = "READY_FOR_REVIEW"
    BLOCKED = "BLOCKED"
    FAILED = "FAILED"


TERMINAL = frozenset({RunState.READY_FOR_REVIEW, RunState.BLOCKED, RunState.FAILED})

_FORWARD: dict[RunState, frozenset[RunState]] = {
    RunState.SPEC_LOADED: frozenset({RunState.PLANNED}),
    RunState.PLANNED: frozenset({RunState.AWAITING_APPROVAL}),
    # A rejected plan goes back to PLANNED.
    RunState.AWAITING_APPROVAL: frozenset({RunState.TESTS_WRITTEN, RunState.PLANNED}),
    RunState.TESTS_WRITTEN: frozenset({RunState.IMPLEMENTED}),
    RunState.IMPLEMENTED: frozenset({RunState.GATED}),
    RunState.GATED: frozenset({RunState.READY_FOR_REVIEW}),
}


def can_transition(src: RunState, dst: RunState) -> bool:
    if src in TERMINAL:
        return False
    if dst in (RunState.BLOCKED, RunState.FAILED):
        return True
    return dst in _FORWARD.get(src, frozenset())
