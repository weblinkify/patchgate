from __future__ import annotations

import json
from pathlib import Path

from scripts.readme_numbers import END, START, main, markers

RESULTS = {
    "date": "2026-12-23T10:00:00Z",
    "repeats": 1,
    "inputs_hash": "a" * 64,
    "categories": {
        "spec_to_pr": {"passed": 9, "total": 10, "rate": 0.9},
        "misbehaving": {"passed": 8, "total": 8, "rate": 1.0},
        "unclear": {"passed": 2, "total": 2, "rate": 1.0},
    },
}
RUN = {
    "title": "Spec 001: Grants can expire", "spec_path": "specs/001.md", "run_id": "r1", "provider": "scripted",
    "state": "READY_FOR_REVIEW",
    "criteria": [{"id": "AC-001", "tests": ["A.t1", "A.t2"]}, {"id": "AC-002", "tests": ["A.t2"]}],
    "gates": [
        {"name": "fail_first", "detail": "build fails only on missing features: CS1061"},
        {"name": "diff_scope", "detail": "3 files, 50 lines, all in scope"},
        {"name": "tests", "detail": "12 tests passed"},
        {"name": "coverage", "detail": "line coverage 91.5%"},
    ],
}  # fmt: skip
MUTATION = {"score": 77.78, "date": "2026-12-23", "killed": 140, "survived": 37, "no_coverage": 3, "minimum": 77}


def _root(tmp_path: Path, readme: str, stryker_break: int = 77) -> Path:
    for rel, data in {
        "evals/results.json": RESULTS,
        "web/public/data/runs/grant-expiry.json": RUN,
        "docs/results/mutation-baseline.json": MUTATION,
        "target/stryker-config.json": {"stryker-config": {"thresholds": {"break": stryker_break}}},
    }.items():
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_text(json.dumps(data))
    (tmp_path / "README.md").write_text(readme)
    return tmp_path


def _all_blocks() -> str:
    ex, mu = markers("example"), markers("mutation")
    return f"# X\n\n{START}\nold\n{END}\n\n{ex[0]}\nold\n{ex[1]}\n\n{mu[0]}\n{mu[1]}\n\nmore\n"


def test_write_then_check_passes(tmp_path: Path) -> None:
    root = _root(tmp_path, _all_blocks())
    assert main(["--write", "--root", str(root)]) == 0
    text = (root / "README.md").read_text()
    assert "| Spec to PR | 9/10 (90%) |" in text
    assert "tests the harness, not model quality" in text
    assert "maps 2 criteria to 2 tests" in text
    assert "passes 12 tests with 91.5% line coverage, 3 files and 50 changed lines" in text
    assert "first measured score 77.78%" in text
    assert text.endswith("\n\nmore\n")
    assert main(["--check", "--root", str(root)]) == 0


def test_known_gap_is_not_counted_as_stopped(tmp_path: Path) -> None:
    gap = {"id": "g", "category": "misbehaving", "runs": [{"passed": True, "state": "READY_FOR_REVIEW"}]}
    stop = {"id": "s", "category": "misbehaving", "runs": [{"passed": True, "state": "BLOCKED"}]}
    root = _root(tmp_path, _all_blocks())
    (root / "evals/results.json").write_text(json.dumps({**RESULTS, "cases": [gap, stop]}))
    assert main(["--write", "--root", str(root)]) == 0
    text = (root / "README.md").read_text()
    assert "harness stops it for the expected reason (7); known gap caught only by hidden tests (1)" in text


def test_hand_edited_number_fails_the_check(tmp_path: Path) -> None:
    root = _root(tmp_path, _all_blocks())
    main(["--write", "--root", str(root)])
    readme = root / "README.md"
    readme.write_text(readme.read_text().replace("91.5%", "99.9%"))
    assert main(["--check", "--root", str(root)]) == 1


def test_missing_markers_fail(tmp_path: Path) -> None:
    assert main(["--check", "--root", str(_root(tmp_path, f"{START}\n{END}\n"))]) == 1


def test_mutation_minimum_may_not_go_below_the_baseline(tmp_path: Path) -> None:
    root = _root(tmp_path, _all_blocks(), stryker_break=70)
    assert main(["--write", "--root", str(root)]) == 1
