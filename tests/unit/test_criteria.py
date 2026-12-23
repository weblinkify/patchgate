from patchgate.domain.criteria import TestOutcome, TracedTest, trace_criteria
from patchgate.domain.verdicts import ReasonCode


def _t(name: str, criteria: list[str], outcome: TestOutcome = TestOutcome.PASSED) -> TracedTest:
    return TracedTest(name=name, criteria=criteria, outcome=outcome)


def test_every_criterion_with_a_passing_test_passes() -> None:
    result = trace_criteria(["AC-001", "AC-002"], [_t("A.x", ["AC-001"]), _t("A.y", ["AC-002", "AC-001"])])
    assert result.ok
    assert result.rows["AC-001"] == ["A.x", "A.y"]
    assert result.rows["AC-002"] == ["A.y"]


def test_criterion_without_test_fails() -> None:
    result = trace_criteria(["AC-001", "AC-002"], [_t("A.x", ["AC-001"])])
    assert not result.ok
    assert (ReasonCode.CRITERION_UNMAPPED, "AC-002") in result.problems


def test_criterion_with_only_failing_tests_fails() -> None:
    result = trace_criteria(["AC-001"], [_t("A.x", ["AC-001"], TestOutcome.FAILED)])
    assert (ReasonCode.CRITERION_NOT_PASSING, "AC-001") in result.problems


def test_unknown_criterion_tag_fails() -> None:
    result = trace_criteria(["AC-001"], [_t("A.x", ["AC-001", "AC-099"])])
    assert (ReasonCode.CRITERION_UNKNOWN, "AC-099") in result.problems
