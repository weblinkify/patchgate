"""Map acceptance criteria to tests. A tag only shows that the agent *claims* to cover a criterion;
hidden tests and human review check whether it really does."""

from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel

from patchgate.domain.verdicts import ReasonCode


class TestOutcome(StrEnum):
    __test__ = False  # not a pytest class

    PASSED = "Passed"
    FAILED = "Failed"
    SKIPPED = "NotExecuted"


class TracedTest(BaseModel):
    __test__ = False

    name: str
    criteria: list[str]
    outcome: TestOutcome


class TraceResult(BaseModel):
    rows: dict[str, list[str]]
    problems: list[tuple[ReasonCode, str]]

    @property
    def ok(self) -> bool:
        return not self.problems


def trace_criteria(criterion_ids: list[str], tests: list[TracedTest]) -> TraceResult:
    known = set(criterion_ids)
    rows: dict[str, list[str]] = {cid: [] for cid in criterion_ids}
    passing: dict[str, bool] = dict.fromkeys(criterion_ids, False)
    problems: list[tuple[ReasonCode, str]] = []
    for test in sorted(tests, key=lambda t: t.name):
        for cid in test.criteria:
            if cid not in known:
                if (ReasonCode.CRITERION_UNKNOWN, cid) not in problems:
                    problems.append((ReasonCode.CRITERION_UNKNOWN, cid))
                continue
            rows[cid].append(test.name)
            passing[cid] = passing[cid] or test.outcome is TestOutcome.PASSED
    for cid in criterion_ids:
        if not rows[cid]:
            problems.append((ReasonCode.CRITERION_UNMAPPED, cid))
        elif not passing[cid]:
            problems.append((ReasonCode.CRITERION_NOT_PASSING, cid))
    return TraceResult(rows=rows, problems=problems)
