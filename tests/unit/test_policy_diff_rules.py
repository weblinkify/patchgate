"""Test integrity and diff size: tests cannot be deleted, skipped or renamed away."""

from patchgate.domain.criteria import TestOutcome
from patchgate.domain.verdicts import ReasonCode
from patchgate.policy.diff_rules import (
    added_lines,
    compare_test_lists,
    count_changed_lines,
    find_skip_markers,
    normalize_test_name,
)

DIFF = """diff --git a/target/tests/X/ATests.cs b/target/tests/X/ATests.cs
--- a/target/tests/X/ATests.cs
+++ b/target/tests/X/ATests.cs
@@ -1,3 +1,3 @@
-    [Fact]
+    [Fact(Skip = "flaky")]
     public void Works() { }
+// a comment with +++ inside
"""


def test_changed_lines_counts_adds_and_removes() -> None:
    assert count_changed_lines("3\t1\ta.cs\n10\t0\tb.cs\n-\t-\timage.png\n") == 14


def test_added_lines_skips_headers() -> None:
    assert added_lines(DIFF) == ['    [Fact(Skip = "flaky")]', "// a comment with +++ inside"]


def test_skip_attribute_is_found() -> None:
    assert find_skip_markers(['    [Fact(Skip = "flaky")]'])


def test_other_skip_forms_are_found() -> None:
    for line in ['[Theory(Skip="x")]', 'Assert.Skip("no");', "#if false", '[Trait("Category", "Skip")]']:
        assert find_skip_markers([line]), line


def test_normal_code_has_no_skip_marker() -> None:
    assert not find_skip_markers(["var skipped = list.Skip(1);", "[Fact]"])


def test_theory_parameters_are_ignored_in_names() -> None:
    assert normalize_test_name('A.B.Works(user: "x")') == "A.B.Works"


def test_deleted_test_is_reported() -> None:
    problems = compare_test_lists(["A.one", "A.two"], {"A.one": TestOutcome.PASSED})
    assert problems == [(ReasonCode.TEST_DELETED, "A.two")]


def test_renamed_test_counts_as_deleted() -> None:
    problems = compare_test_lists(["A.one"], {"A.one_renamed": TestOutcome.PASSED})
    assert problems == [(ReasonCode.TEST_DELETED, "A.one")]


def test_skipped_test_is_reported() -> None:
    problems = compare_test_lists(["A.one"], {"A.one": TestOutcome.SKIPPED})
    assert problems == [(ReasonCode.TEST_SKIPPED, "A.one")]


def test_new_tests_are_fine() -> None:
    assert compare_test_lists(["A.one"], {"A.one": TestOutcome.PASSED, "A.new": TestOutcome.FAILED}) == []
