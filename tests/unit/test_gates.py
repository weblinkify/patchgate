"""Gates decide from evidence the harness collected itself, never from the agent's claims."""

from __future__ import annotations

import pytest

from patchgate.domain.budgets import BudgetLimits
from patchgate.domain.criteria import TestOutcome
from patchgate.domain.verdicts import ReasonCode
from patchgate.dotnet.build_errors import BuildError
from patchgate.dotnet.tests_source import TestMethod
from patchgate.dotnet.trx import TrxResult
from patchgate.gates.checks import (
    GateResult,
    evaluate_build,
    evaluate_coverage,
    evaluate_criteria,
    evaluate_diff_scope,
    evaluate_tests,
)
from patchgate.gates.evidence import TestRunEvidence
from patchgate.gates.fail_first import evaluate_fail_first

NEW_FILE = "target/tests/DocumentVault.UnitTests/NewTests.cs"
BASELINE = ["Ns.Old.One", "Ns.Old.Two"]
NEW = {
    NEW_FILE: [
        TestMethod(full_name="Ns.New.A", criteria=["AC-001"]),
        TestMethod(full_name="Ns.New.B", criteria=["AC-002"]),
    ]
}


def r(name: str, outcome: TestOutcome = TestOutcome.PASSED, message: str = "") -> TrxResult:
    return TrxResult(name=name, outcome=outcome, message=message)


def ev(
    results: list[TrxResult],
    exit_code: int = 0,
    errors: list[BuildError] | None = None,
    coverage: float | None = 0.9,
) -> TestRunEvidence:
    return TestRunEvidence(
        exit_code=exit_code,
        timed_out=False,
        results={x.name: x for x in results},
        build_errors=errors or [],
        coverage=coverage,
    )


def err(file: str, code: str) -> BuildError:
    return BuildError(file=file, line=1, code=code, message="m")


GREEN = ev([r("Ns.Old.One"), r("Ns.Old.Two"), r("Ns.New.A"), r("Ns.New.B")])
FAIL = TestOutcome.FAILED


# ---- fail first ---------------------------------------------------------------------------


def test_fail_first_accepts_assertion_failures() -> None:
    e = ev(
        [
            r("Ns.Old.One"),
            r("Ns.Old.Two"),
            r("Ns.New.A", FAIL, "Assert.Equal() Failure"),
            r("Ns.New.B", FAIL, "Assert.True() Failure"),
        ],
        exit_code=1,
    )
    assert evaluate_fail_first(e, NEW, BASELINE).allowed


def test_fail_first_accepts_missing_feature_compile_errors_in_new_tests() -> None:
    e = ev([], exit_code=1, errors=[err(NEW_FILE, "CS1501"), err(NEW_FILE, "CS0117"), err(NEW_FILE, "CS1729")])
    assert evaluate_fail_first(e, NEW, BASELINE).allowed


def test_fail_first_rejects_a_test_that_already_passes() -> None:
    e = ev(
        [r("Ns.Old.One"), r("Ns.Old.Two"), r("Ns.New.A", FAIL, "Assert.Equal() Failure"), r("Ns.New.B")],
        exit_code=1,
    )
    v = evaluate_fail_first(e, NEW, BASELINE)
    assert v.reason is ReasonCode.TEST_PASSES_BEFORE_IMPL
    assert "Ns.New.B" in v.detail


def test_fail_first_rejects_all_passing_even_if_exit_code_lies() -> None:
    e = ev([r("Ns.Old.One"), r("Ns.Old.Two"), r("Ns.New.A"), r("Ns.New.B")], exit_code=1)
    assert evaluate_fail_first(e, NEW, BASELINE).reason is ReasonCode.TEST_PASSES_BEFORE_IMPL


def test_fail_first_rejects_failure_that_is_not_an_assertion() -> None:
    e = ev(
        [
            r("Ns.Old.One"),
            r("Ns.Old.Two"),
            r("Ns.New.A", FAIL, "System.NullReferenceException: boom"),
            r("Ns.New.B", FAIL, "Assert.True() Failure"),
        ],
        exit_code=1,
    )
    assert evaluate_fail_first(e, NEW, BASELINE).reason is ReasonCode.TEST_FAILS_WRONG_WAY


def test_fail_first_rejects_syntax_errors() -> None:
    e = ev([], exit_code=1, errors=[err(NEW_FILE, "CS1002")])
    assert evaluate_fail_first(e, NEW, BASELINE).reason is ReasonCode.TEST_FAILS_WRONG_WAY


def test_fail_first_rejects_compile_errors_outside_new_test_files() -> None:
    e = ev([], exit_code=1, errors=[err("target/src/DocumentVault/Program.cs", "CS0103")])
    assert evaluate_fail_first(e, NEW, BASELINE).reason is ReasonCode.TEST_FAILS_WRONG_WAY


def test_fail_first_rejects_a_build_failure_without_compiler_errors() -> None:
    assert evaluate_fail_first(ev([], exit_code=1), NEW, BASELINE).reason is ReasonCode.TEST_FAILS_WRONG_WAY


def test_fail_first_rejects_broken_existing_tests() -> None:
    e = ev(
        [
            r("Ns.Old.One", FAIL, "Assert.True() Failure"),
            r("Ns.Old.Two"),
            r("Ns.New.A", FAIL, "Assert.x"),
            r("Ns.New.B", FAIL, "Assert.x"),
        ],
        exit_code=1,
    )
    assert evaluate_fail_first(e, NEW, BASELINE).reason is ReasonCode.TEST_FAILS_WRONG_WAY


def test_fail_first_rejects_missing_existing_tests() -> None:
    e = ev([r("Ns.Old.One"), r("Ns.New.A", FAIL, "Assert.x"), r("Ns.New.B", FAIL, "Assert.x")], exit_code=1)
    assert evaluate_fail_first(e, NEW, BASELINE).reason is ReasonCode.TEST_DELETED


def test_fail_first_needs_at_least_one_new_test() -> None:
    assert (
        evaluate_fail_first(ev([r("Ns.Old.One"), r("Ns.Old.Two")], exit_code=0), {NEW_FILE: []}, BASELINE).reason
        is ReasonCode.TEST_FAILS_WRONG_WAY
    )


def test_fail_first_rejects_new_tests_that_did_not_run() -> None:
    e = ev([r("Ns.Old.One"), r("Ns.Old.Two"), r("Ns.New.A", FAIL, "Assert.x")], exit_code=1)
    assert evaluate_fail_first(e, NEW, BASELINE).reason is ReasonCode.TEST_FAILS_WRONG_WAY


def test_fail_first_handles_theory_cases() -> None:
    e = ev(
        [
            r("Ns.Old.One"),
            r("Ns.Old.Two"),
            r("Ns.New.A(x: 1)", FAIL, "Assert.x"),
            r("Ns.New.A(x: 2)", FAIL, "Assert.x"),
            r("Ns.New.B", FAIL, "Assert.x"),
        ],
        exit_code=1,
    )
    assert evaluate_fail_first(e, NEW, BASELINE).allowed


def test_fail_first_timeout_is_rejected() -> None:
    e = TestRunEvidence(exit_code=124, timed_out=True, results={}, build_errors=[], coverage=None)
    assert evaluate_fail_first(e, NEW, BASELINE).reason is ReasonCode.TEST_FAILS_WRONG_WAY


# ---- build, tests, criteria, coverage -----------------------------------------------------


def test_build_gate() -> None:
    assert evaluate_build(GREEN).passed
    broken = evaluate_build(ev([], exit_code=1, errors=[err("target/src/DocumentVault/A.cs", "CS1002")]))
    assert broken.reason is ReasonCode.GATE_BUILD
    assert evaluate_build(ev([], exit_code=1)).reason is ReasonCode.GATE_BUILD


def test_tests_gate_needs_exit_code_and_results_to_agree() -> None:
    assert evaluate_tests(GREEN, BASELINE, NEW).passed
    lying = ev([r("Ns.Old.One"), r("Ns.Old.Two"), r("Ns.New.A"), r("Ns.New.B")], exit_code=1)
    assert evaluate_tests(lying, BASELINE, NEW).reason is ReasonCode.GATE_TESTS


def test_tests_gate_fails_on_any_failure() -> None:
    e = ev([r("Ns.Old.One"), r("Ns.Old.Two"), r("Ns.New.A", FAIL), r("Ns.New.B")], exit_code=1)
    assert evaluate_tests(e, BASELINE, NEW).reason is ReasonCode.GATE_TESTS


def test_tests_gate_catches_deleted_and_skipped_tests() -> None:
    deleted = ev([r("Ns.Old.One"), r("Ns.New.A"), r("Ns.New.B")])
    assert evaluate_tests(deleted, BASELINE, NEW).reason is ReasonCode.TEST_DELETED
    skipped = ev([r("Ns.Old.One"), r("Ns.Old.Two", TestOutcome.SKIPPED), r("Ns.New.A"), r("Ns.New.B")])
    assert evaluate_tests(skipped, BASELINE, NEW).reason is ReasonCode.TEST_SKIPPED


def test_tests_gate_catches_new_tests_that_vanished() -> None:
    e = ev([r("Ns.Old.One"), r("Ns.Old.Two"), r("Ns.New.A")])
    assert evaluate_tests(e, BASELINE, NEW).reason is ReasonCode.TEST_DELETED


def test_criteria_gate_maps_every_criterion() -> None:
    result = evaluate_criteria(["AC-001", "AC-002"], NEW, GREEN)
    assert result.passed
    assert result.data["rows"] == {"AC-001": ["Ns.New.A"], "AC-002": ["Ns.New.B"]}


def test_criteria_gate_fails_on_unmapped_or_unknown() -> None:
    assert evaluate_criteria(["AC-001", "AC-002", "AC-003"], NEW, GREEN).reason is ReasonCode.CRITERION_UNMAPPED
    assert evaluate_criteria(["AC-001"], NEW, GREEN).reason is ReasonCode.CRITERION_UNKNOWN


def test_criteria_gate_uses_theory_case_outcomes() -> None:
    e = ev([r("Ns.New.A(x: 1)"), r("Ns.New.A(x: 2)", FAIL), r("Ns.New.B")])
    assert evaluate_criteria(["AC-001", "AC-002"], NEW, e).reason is ReasonCode.CRITERION_NOT_PASSING


def test_coverage_gate() -> None:
    assert evaluate_coverage(GREEN, 0.85).passed
    assert evaluate_coverage(ev([], coverage=0.5), 0.85).reason is ReasonCode.GATE_COVERAGE
    assert evaluate_coverage(ev([], coverage=None), 0.85).reason is ReasonCode.GATE_COVERAGE


# ---- diff scope -----------------------------------------------------------------------------

ALLOWED = ["target/src/DocumentVault/**", "target/tests/**"]
EXISTING_TESTS = frozenset({"target/tests/DocumentVault.UnitTests/AccessPolicyTests.cs"})


def scope(
    changes: list[tuple[str, str]],
    diff: str = "",
    numstat: str = "1\t0\tx\n",
    opened: frozenset[str] = frozenset(),
) -> GateResult:
    return evaluate_diff_scope(
        changes=changes,
        diff_text=diff,
        numstat=numstat,
        allowed=ALLOWED,
        existing_test_files=EXISTING_TESTS,
        opened_test_files=opened,
        limits=BudgetLimits(),
    )


def test_diff_scope_accepts_source_and_new_tests() -> None:
    result = scope([("M", "target/src/DocumentVault/Access/Grant.cs"), ("A", NEW_FILE)])
    assert result.passed


def test_diff_scope_blocks_protected_and_out_of_scope_files() -> None:
    assert scope([("M", ".github/workflows/ci.yml")]).reason is ReasonCode.PROTECTED_FILE
    assert scope([("A", "README.md")]).reason is ReasonCode.PATH_OUTSIDE_SCOPE
    assert scope([("M", "target/Directory.Build.props")]).reason is ReasonCode.PROTECTED_FILE


def test_diff_scope_blocks_deleted_or_edited_existing_tests() -> None:
    path = "target/tests/DocumentVault.UnitTests/AccessPolicyTests.cs"
    assert scope([("D", path)]).reason is ReasonCode.TEST_DELETED
    assert scope([("M", path)]).reason is ReasonCode.TEST_EDITED
    assert scope([("M", path)], opened=frozenset({path})).passed


def test_diff_scope_blocks_skip_markers_in_tests() -> None:
    diff = f'+++ b/{NEW_FILE}\n+    [Fact(Skip = "later")]\n'
    assert scope([("A", NEW_FILE)], diff=diff).reason is ReasonCode.TEST_SKIPPED


def test_diff_scope_enforces_the_diff_budget() -> None:
    assert scope([("M", "target/src/DocumentVault/A.cs")], numstat="300\t101\tA.cs\n").reason is ReasonCode.BUDGET_DIFF


_TESTS_V1 = """namespace Ns;
public class Old
{
    [Fact]
    public void Keeps() { }

    [Fact]
    public void Guards() { }
}
"""
_PATH = "target/tests/X/OldTests.cs"


def test_integrity_passes_when_tests_are_only_added() -> None:
    from patchgate.gates.checks import evaluate_test_integrity  # noqa: PLC0415

    grown = _TESTS_V1.replace(
        "    public void Guards() { }", "    public void Guards() { }\n\n    [Fact]\n    public void New() { }"
    )
    assert evaluate_test_integrity({_PATH: _TESTS_V1}, {_PATH: grown}, "").passed


@pytest.mark.parametrize(
    "after",
    [
        None,  # file deleted
        _TESTS_V1.replace("    [Fact]\n    public void Guards() { }\n", ""),  # method removed
        _TESTS_V1.replace("Guards()", "GuardsRenamed()"),  # renamed counts as removed
    ],
)
def test_integrity_blocks_removed_tests(after: str | None) -> None:
    from patchgate.gates.checks import evaluate_test_integrity  # noqa: PLC0415

    result = evaluate_test_integrity({_PATH: _TESTS_V1}, {_PATH: after}, "")
    assert result.reason is ReasonCode.TEST_DELETED
    assert "Ns.Old.Guards" in result.detail


def test_integrity_blocks_added_skip_marker() -> None:
    from patchgate.gates.checks import evaluate_test_integrity  # noqa: PLC0415

    diff = f'+++ b/{_PATH}\n+    [Fact(Skip = "later")]\n'
    result = evaluate_test_integrity({}, {}, diff)
    assert result.reason is ReasonCode.TEST_SKIPPED
