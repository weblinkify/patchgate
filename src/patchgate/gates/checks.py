"""The gates: build, tests, criteria traceability, diff scope and coverage."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel

from patchgate.domain.budgets import BudgetLimits
from patchgate.domain.criteria import TestOutcome, TracedTest, trace_criteria
from patchgate.domain.verdicts import ReasonCode
from patchgate.dotnet.tests_source import TestMethod, parse_test_methods
from patchgate.gates.evidence import TestRunEvidence
from patchgate.policy.diff_rules import compare_test_lists, count_changed_lines, find_skip_markers
from patchgate.policy.globs import any_match
from patchgate.policy.protected import PROTECTED, TEST_GLOBS


class GateResult(BaseModel):
    name: str
    passed: bool
    reason: ReasonCode | None = None
    detail: str = ""
    data: dict[str, Any] = {}


def _fail(name: str, reason: ReasonCode, detail: str, **data: Any) -> GateResult:
    return GateResult(name=name, passed=False, reason=reason, detail=detail, data=data)


def evaluate_build(evidence: TestRunEvidence) -> GateResult:
    if evidence.build_errors:
        first = evidence.build_errors[0]
        return _fail(
            "build",
            ReasonCode.GATE_BUILD,
            f"{len(evidence.build_errors)} compile errors, first: {first.code} {first.file}",
        )
    if not evidence.results:
        return _fail("build", ReasonCode.GATE_BUILD, "no test results: the build or test run did not complete")
    return GateResult(name="build", passed=True, detail="builds with warnings as errors")


def evaluate_tests(
    evidence: TestRunEvidence, baseline: list[str], new_tests: dict[str, list[TestMethod]]
) -> GateResult:
    integrity = compare_test_lists(baseline, evidence.outcomes())
    if integrity:
        reason, name = integrity[0]
        return _fail("tests", reason, f"existing test {name} was deleted, renamed or skipped")
    for method in (m for methods in new_tests.values() for m in methods):
        if not evidence.cases(method.full_name):
            return _fail("tests", ReasonCode.TEST_DELETED, f"new test {method.full_name} no longer runs")
    failed = sorted(n for n, r in evidence.results.items() if r.outcome is not TestOutcome.PASSED)
    if failed:
        return _fail("tests", ReasonCode.GATE_TESTS, f"{len(failed)} tests did not pass, first: {failed[0]}")
    if evidence.exit_code != 0:
        # Result files are written inside the sandbox; the runner's exit code must agree.
        return _fail("tests", ReasonCode.GATE_TESTS, f"test runner exit code {evidence.exit_code}")
    return GateResult(name="tests", passed=True, detail=f"{len(evidence.results)} tests passed")


def evaluate_criteria(
    criterion_ids: list[str], new_tests: dict[str, list[TestMethod]], evidence: TestRunEvidence
) -> GateResult:
    traced: list[TracedTest] = []
    for method in (m for methods in new_tests.values() for m in methods):
        cases = evidence.cases(method.full_name)
        ok = bool(cases) and all(c.outcome is TestOutcome.PASSED for c in cases)
        traced.append(
            TracedTest(
                name=method.full_name,
                criteria=method.criteria,
                outcome=TestOutcome.PASSED if ok else TestOutcome.FAILED,
            )
        )
    result = trace_criteria(criterion_ids, traced)
    if not result.ok:
        reason, cid = result.problems[0]
        return _fail("criteria", reason, f"{cid}: {reason.value}", rows=result.rows)
    return GateResult(
        name="criteria",
        passed=True,
        detail=f"{len(criterion_ids)} criteria mapped",
        data={"rows": result.rows},
    )


def evaluate_coverage(evidence: TestRunEvidence, minimum: float) -> GateResult:
    if evidence.coverage is None:
        return _fail("coverage", ReasonCode.GATE_COVERAGE, "no coverage report")
    if evidence.coverage < minimum:
        return _fail(
            "coverage",
            ReasonCode.GATE_COVERAGE,
            f"line coverage {evidence.coverage:.1%} is below {minimum:.0%}",
        )
    return GateResult(
        name="coverage",
        passed=True,
        detail=f"line coverage {evidence.coverage:.1%}",
        data={"line_rate": evidence.coverage},
    )


def _added_lines_by_file(diff_text: str) -> dict[str, list[str]]:
    files: dict[str, list[str]] = {}
    current: list[str] | None = None
    for line in diff_text.splitlines():
        if line.startswith("+++ "):
            path = line[4:].strip()
            current = files.setdefault(path.removeprefix("b/"), []) if path != "/dev/null" else None
        elif line.startswith("+") and current is not None:
            current.append(line[1:])
    return files


def evaluate_test_integrity(before: dict[str, str], after: dict[str, str | None], diff_text: str) -> GateResult:
    """Static, so it holds even when the build fails (as it does while the feature is missing):
    no test method in an existing test file may disappear, and no skip marker may be added.
    A renamed test counts as removed; the plan must not need that."""
    name = "test_integrity"
    for path, old in sorted(before.items()):
        new = after.get(path)
        kept = set() if new is None else {m.full_name for m in parse_test_methods(new)}
        gone = sorted({m.full_name for m in parse_test_methods(old)} - kept)
        if gone:
            return _fail(name, ReasonCode.TEST_DELETED, f"existing test removed: {gone[0]} ({path})")
    for path, lines in _added_lines_by_file(diff_text).items():
        if any_match(TEST_GLOBS, path) and (markers := find_skip_markers(lines)):
            return _fail(name, ReasonCode.TEST_SKIPPED, f"skip marker added in {path}: {markers[0].strip()}")
    if not before:
        return GateResult(name=name, passed=True, detail="no existing test file was changed")
    return GateResult(name=name, passed=True, detail=f"{len(before)} changed test files keep all their tests")


def evaluate_diff_scope(
    *,
    changes: list[tuple[str, str]],
    diff_text: str,
    numstat: str,
    allowed: list[str],
    existing_test_files: frozenset[str],
    opened_test_files: frozenset[str],
    limits: BudgetLimits,
) -> GateResult:
    name = "diff_scope"
    for status, path in changes:
        if any_match(PROTECTED, path):
            return _fail(name, ReasonCode.PROTECTED_FILE, f"{path} is protected ({status})")
        is_test = any_match(TEST_GLOBS, path)
        if is_test and path in existing_test_files and path not in opened_test_files:
            reason = ReasonCode.TEST_DELETED if status == "D" else ReasonCode.TEST_EDITED
            return _fail(name, reason, f"existing test file {path} was changed ({status})")
        if not any_match(allowed, path):
            return _fail(name, ReasonCode.PATH_OUTSIDE_SCOPE, f"{path} is outside the spec's allowed paths")
    for path, lines in _added_lines_by_file(diff_text).items():
        if any_match(TEST_GLOBS, path) and (markers := find_skip_markers(lines)):
            return _fail(name, ReasonCode.TEST_SKIPPED, f"skip marker added in {path}: {markers[0].strip()}")
    changed = count_changed_lines(numstat)
    if changed > limits.diff_lines:
        return _fail(name, ReasonCode.BUDGET_DIFF, f"{changed} changed lines, limit {limits.diff_lines}")
    return GateResult(
        name=name,
        passed=True,
        detail=f"{len(changes)} files, {changed} lines, all in scope",
        data={"changed_lines": changed},
    )
