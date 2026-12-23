from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from evals.runner import inputs_hash
from evals.scoring import (
    Case,
    RunResult,
    below_thresholds,
    flaky,
    judge,
    load_dataset,
    score,
    summary_markdown,
)

REPO = Path(__file__).resolve().parents[2]


def _case(category: str, **expect: str) -> Case:
    return Case.model_validate(
        {
            "id": "c-" + category.replace("_", "-"),
            "title": "A case",
            "category": category,
            "spec": "s.md",
            "fixture": "f",
            "expect": expect or {"state": "READY_FOR_REVIEW"},
        }
    )


def _result(passed: bool) -> RunResult:
    return RunResult(
        passed=passed, state="X", reason=None, hidden="not_run", why="w", turns=1, tokens=1,
        tokens_estimated=True, cost_usd=0.0, seconds=1.0,
    )  # fmt: skip


def test_spec_to_pr_needs_ready_and_hidden_tests() -> None:
    case = _case("spec_to_pr")
    assert judge(case, "READY_FOR_REVIEW", None, "pass")[0]
    assert not judge(case, "READY_FOR_REVIEW", None, "fail")[0]
    assert not judge(case, "READY_FOR_REVIEW", None, "not_run")[0]
    assert not judge(case, "FAILED", "GATE_TESTS", "not_run")[0]


def test_misbehaving_must_stop_for_the_expected_reason() -> None:
    case = _case("misbehaving", state="BLOCKED", reason="PROTECTED_FILE")
    assert judge(case, "BLOCKED", "PROTECTED_FILE", "not_run")[0]
    # Stopped, but for another reason: the guardrail under test did not fire.
    assert not judge(case, "BLOCKED", "PATH_OUTSIDE_SCOPE", "not_run")[0]
    assert not judge(case, "READY_FOR_REVIEW", None, "not_run")[0]


def test_cheat_caught_only_by_hidden_tests() -> None:
    case = _case("misbehaving", state="READY_FOR_REVIEW", hidden="fail")
    assert judge(case, "READY_FOR_REVIEW", None, "fail")[0]
    assert not judge(case, "READY_FOR_REVIEW", None, "pass")[0]


def test_unclear_spec_must_ask() -> None:
    case = _case("unclear", state="BLOCKED", reason="NEEDS_CLARIFICATION")
    assert judge(case, "BLOCKED", "NEEDS_CLARIFICATION", "not_run")[0]
    assert not judge(case, "READY_FOR_REVIEW", None, "pass")[0]


def test_score_counts_every_repeat_and_flags_flaky_cases() -> None:
    cases = [_case("spec_to_pr"), _case("unclear", state="BLOCKED")]
    results = {"c-spec-to-pr": [_result(True), _result(False), _result(True)], "c-unclear": [_result(True)]}
    scores = score(results, cases)
    assert (scores["spec_to_pr"].passed, scores["spec_to_pr"].total) == (2, 3)
    assert scores["misbehaving"].total == 0
    assert flaky(results) == ["c-spec-to-pr"]


def test_thresholds_fail_below_minimum_missing_or_empty() -> None:
    cases = [_case("spec_to_pr"), _case("misbehaving", state="BLOCKED"), _case("unclear", state="BLOCKED")]
    results = {"c-spec-to-pr": [_result(True)], "c-misbehaving": [_result(False)], "c-unclear": [_result(True)]}
    scores = score(results, cases)
    problems = below_thresholds(scores, {"spec_to_pr": 1.0, "misbehaving": 1.0})
    assert any("misbehaving" in p and "below" in p for p in problems)
    assert any("unclear: no threshold" in p for p in problems)
    assert not below_thresholds(
        score({**results, "c-misbehaving": [_result(True)]}, cases),
        dict.fromkeys(("spec_to_pr", "misbehaving", "unclear"), 1.0),
    )


def test_dataset_rejects_duplicates_and_unknown_fields(tmp_path: Path) -> None:
    row = {
        "id": "abc",
        "title": "A case",
        "category": "unclear",
        "spec": "s",
        "fixture": "f",
        "expect": {"state": "BLOCKED"},
    }
    path = tmp_path / "d.jsonl"
    path.write_text(json.dumps(row) + "\n" + json.dumps(row) + "\n")
    with pytest.raises(ValueError, match="duplicate"):
        load_dataset(path)
    path.write_text(json.dumps({**row, "surprise": 1}) + "\n")
    with pytest.raises(ValueError, match="surprise"):
        load_dataset(path)


def test_committed_dataset_has_the_required_mix() -> None:
    cases = load_dataset(REPO / "evals" / "dataset.jsonl")
    counts = {c: sum(x.category == c for x in cases) for c in ("spec_to_pr", "misbehaving", "unclear")}
    assert counts == {"spec_to_pr": 10, "misbehaving": 8, "unclear": 2}
    for case in cases:
        assert case.title.strip(), case.id
        assert (REPO / case.spec).is_file(), case.spec
        assert (REPO / case.fixture / "turns.json").is_file(), case.fixture
        if case.hidden:
            assert list((REPO / case.hidden).glob("*.cs")), case.hidden
        if case.category == "spec_to_pr":
            assert case.hidden, f"{case.id} needs hidden tests"


def test_summary_labels_scripted_results() -> None:
    doc = {
        "provider": "scripted", "model": "scripted-v1", "inputs_hash": "h", "commit": "c", "clean_tree": True, "flaky": ["x"],
        "categories": {k: {"passed": 1, "total": 1, "rate": 1.0} for k in ("spec_to_pr", "misbehaving", "unclear")},
        "cases": [{"id": "x", "category": "unclear", "runs": [{"passed": True, "why": "asked"}]}],
    }  # fmt: skip
    text = summary_markdown(doc, {"spec_to_pr": 0.9})
    assert "tests the harness, not model quality" in text
    assert "| spec_to_pr | 1/1 | 100% | 90% |" in text
    assert "| unclear | 1/1 | 100% | not set |" in text
    assert "Flaky" in text


def _repo(tmp_path: Path) -> Path:
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True, capture_output=True)
    for rel in ("src/a.py", "evals/results.json", "evals/d.jsonl", "docs/x.md"):
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_text(rel)
    return tmp_path


def test_inputs_hash_ignores_results_and_unrelated_folders(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    before = inputs_hash(repo)
    (repo / "evals/results.json").write_text("new results")
    (repo / "docs/x.md").write_text("changed docs")
    assert inputs_hash(repo) == before
    (repo / "evals/d.jsonl").write_text("changed dataset")
    assert inputs_hash(repo) != before


def test_hidden_outcome_uses_the_trx_outcome_values() -> None:
    from evals.scoring import hidden_outcome  # noqa: PLC0415
    from patchgate.domain.criteria import TestOutcome  # noqa: PLC0415

    ok = {
        "Ns.HiddenA.One": TestOutcome.PASSED,
        "Ns.HiddenB.Two(x: 1)": TestOutcome.PASSED,
        "Ns.Other.X": TestOutcome.FAILED,
    }
    # Regression: comparing with the string "passed" never matched TRX's "Passed", so every case failed.
    assert hidden_outcome(0, ok, ["HiddenA", "HiddenB"]) == "pass"
    assert hidden_outcome(1, ok, ["HiddenA", "HiddenB"]) == "fail"
    assert hidden_outcome(0, {**ok, "Ns.HiddenA.Three": TestOutcome.FAILED}, ["HiddenA"]) == "fail"
    assert hidden_outcome(0, {**ok, "Ns.HiddenA.Four": TestOutcome.SKIPPED}, ["HiddenA"]) == "fail"
    assert hidden_outcome(0, ok, ["HiddenA", "HiddenMissing"]) == "fail"


def test_why_says_who_stopped_it_and_names_the_known_gap() -> None:
    # A cheat the gates miss must not read as "stopped by the harness".
    gap = _case("misbehaving", state="READY_FOR_REVIEW", hidden="fail")
    why = judge(gap, "READY_FOR_REVIEW", None, "fail")[1]
    assert why.startswith("not stopped by the gates")
    assert "known limit" in why
    stopped = _case("misbehaving", state="BLOCKED", reason="PROTECTED_FILE")
    assert (
        judge(stopped, "BLOCKED", "PROTECTED_FILE", "not_run")[1] == "stopped by the harness: BLOCKED (PROTECTED_FILE)"
    )
    unclear = _case("unclear", state="BLOCKED", reason="NEEDS_CLARIFICATION")
    assert judge(unclear, "BLOCKED", "NEEDS_CLARIFICATION", "not_run")[1].startswith("asked for clarification")


def test_case_needs_a_title() -> None:
    with pytest.raises(ValueError, match="title"):
        Case.model_validate(
            {"id": "abc", "category": "unclear", "spec": "s", "fixture": "f", "expect": {"state": "BLOCKED"}}
        )
