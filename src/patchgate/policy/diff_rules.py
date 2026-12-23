"""Diff rules: change size, skip markers added to tests, and the before/after test list."""

from __future__ import annotations

import re
from collections.abc import Mapping

from patchgate.domain.criteria import TestOutcome
from patchgate.domain.verdicts import ReasonCode

_SKIP_MARKERS = (
    re.compile(r"\[\s*(?:Fact|Theory|SkippableFact|SkippableTheory)\s*\([^)]*\bSkip\s*="),
    re.compile(r"\bSkip\s*=\s*\""),
    re.compile(r"\bAssert\.Skip(?:When|Unless)?\s*\("),
    re.compile(r"^\s*#\s*if\s+false\b"),
    re.compile(r"\[\s*Trait\s*\(\s*\"Category\"\s*,\s*\"Skip"),
    re.compile(r"\[\s*Ignore\b"),
)


def count_changed_lines(numstat: str) -> int:
    """Sum added + removed lines from `git diff --numstat`. Binary files ('-') count as 0."""
    total = 0
    for line in numstat.splitlines():
        parts = line.split("\t")
        if len(parts) >= 3:
            total += sum(int(p) for p in parts[:2] if p.isdigit())
    return total


def added_lines(unified_diff: str) -> list[str]:
    return [
        line[1:] for line in unified_diff.splitlines() if line.startswith("+") and not line.startswith("+++ ")
    ]


def find_skip_markers(lines: list[str]) -> list[str]:
    return [line for line in lines if any(p.search(line) for p in _SKIP_MARKERS)]


def normalize_test_name(name: str) -> str:
    """'Ns.Class.Method(x: 1)' -> 'Ns.Class.Method'. Theory cases share one name."""
    return name.split("(", 1)[0].strip()


def compare_test_lists(before: list[str], after: Mapping[str, TestOutcome]) -> list[tuple[ReasonCode, str]]:
    """Every test that existed before must still exist and must not be skipped."""
    outcomes: dict[str, TestOutcome] = {}
    for name, outcome in after.items():
        key = normalize_test_name(name)
        # For theories, one skipped case is enough to report the test.
        if outcomes.get(key) is not TestOutcome.SKIPPED:
            outcomes[key] = outcome
    problems: list[tuple[ReasonCode, str]] = []
    for name in sorted({normalize_test_name(n) for n in before}):
        if name not in outcomes:
            problems.append((ReasonCode.TEST_DELETED, name))
        elif outcomes[name] is TestOutcome.SKIPPED:
            problems.append((ReasonCode.TEST_SKIPPED, name))
    return problems
