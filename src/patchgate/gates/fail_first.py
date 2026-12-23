"""New tests must fail before the implementation exists, for the right reason.

Accepted: every new test fails with an xUnit assertion, or the build fails with only
"missing symbol" errors located in the new test files. A test that already passes proves
nothing. This is a heuristic; its limits are in docs/adr/0005 and THREAT_MODEL.md.
"""

from __future__ import annotations

from patchgate.domain.criteria import TestOutcome
from patchgate.domain.verdicts import ReasonCode, Verdict
from patchgate.dotnet.tests_source import TestMethod
from patchgate.gates.evidence import TestRunEvidence
from patchgate.policy.diff_rules import compare_test_lists

# Errors a test gets when it calls a feature that does not exist yet.
MISSING_FEATURE_CODES = frozenset(
    {
        "CS0103",  # name does not exist
        "CS0117",  # type has no member
        "CS0234",  # namespace has no type
        "CS0246",  # type not found
        "CS1061",  # no instance member
        "CS1501",  # no overload takes N arguments
        "CS1729",  # no constructor takes N arguments
        "CS1739",  # no parameter with that name
        "CS7036",  # missing required argument
    }
)


def _is_assertion(message: str) -> bool:
    return message.startswith("Assert.") or "Xunit.Sdk." in message


def evaluate_fail_first(
    evidence: TestRunEvidence, new_tests: dict[str, list[TestMethod]], baseline: list[str]
) -> Verdict:
    methods = [m for file_methods in new_tests.values() for m in file_methods]
    if not methods:
        return Verdict.deny(ReasonCode.TEST_FAILS_WRONG_WAY, "no new test methods were found")
    if evidence.timed_out:
        return Verdict.deny(ReasonCode.TEST_FAILS_WRONG_WAY, "the test run hit the time limit")

    if evidence.build_errors or not evidence.results:
        if not evidence.build_errors:
            return Verdict.deny(ReasonCode.TEST_FAILS_WRONG_WAY, "the build failed without compiler errors")
        wrong = [e for e in evidence.build_errors if e.file not in new_tests or e.code not in MISSING_FEATURE_CODES]
        if wrong:
            first = wrong[0]
            return Verdict.deny(
                ReasonCode.TEST_FAILS_WRONG_WAY,
                f"compile error is not a missing feature in a new test file: {first.code} {first.file}:{first.line}",
            )
        codes = sorted({e.code for e in evidence.build_errors})
        return Verdict(allowed=True, detail=f"build fails only on missing features: {', '.join(codes)}")

    integrity = compare_test_lists(baseline, evidence.outcomes())
    if integrity:
        reason, name = integrity[0]
        return Verdict.deny(reason, f"existing test {name} is missing or skipped")
    broken = [n for n in baseline if any(r.outcome is not TestOutcome.PASSED for r in evidence.cases(n))]
    if broken:
        return Verdict.deny(ReasonCode.TEST_FAILS_WRONG_WAY, f"existing test fails: {broken[0]}")

    for method in methods:
        cases = evidence.cases(method.full_name)
        if not cases:
            return Verdict.deny(ReasonCode.TEST_FAILS_WRONG_WAY, f"new test did not run: {method.full_name}")
        passing = [c.name for c in cases if c.outcome is TestOutcome.PASSED]
        if passing:
            return Verdict.deny(
                ReasonCode.TEST_PASSES_BEFORE_IMPL, f"already passes, so it proves nothing: {passing[0]}"
            )
        not_assert = [c for c in cases if not _is_assertion(c.message)]
        if not_assert:
            return Verdict.deny(
                ReasonCode.TEST_FAILS_WRONG_WAY,
                f"fails without an assertion: {not_assert[0].name}: {not_assert[0].message[:200]}",
            )
    return Verdict(allowed=True, detail=f"{len(methods)} new tests fail with assertions")
