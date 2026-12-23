from __future__ import annotations

import json
from pathlib import Path

from scripts.readme_numbers import END, START, main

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


def _root(tmp_path: Path, readme: str) -> Path:
    (tmp_path / "evals").mkdir()
    (tmp_path / "evals/results.json").write_text(json.dumps(RESULTS))
    (tmp_path / "README.md").write_text(readme)
    return tmp_path


def test_write_then_check_passes(tmp_path: Path) -> None:
    root = _root(tmp_path, f"# X\n\n{START}\nold\n{END}\n\nmore\n")
    assert main(["--write", "--root", str(root)]) == 0
    text = (root / "README.md").read_text()
    assert "| Spec to PR | 9/10 (90%) |" in text
    assert "tests the harness, not model quality" in text
    assert text.endswith("\n\nmore\n")
    assert main(["--check", "--root", str(root)]) == 0


def test_hand_edited_number_fails_the_check(tmp_path: Path) -> None:
    root = _root(tmp_path, f"{START}\n{END}\n")
    main(["--write", "--root", str(root)])
    readme = root / "README.md"
    readme.write_text(readme.read_text().replace("9/10 (90%)", "10/10 (100%)"))
    assert main(["--check", "--root", str(root)]) == 1


def test_missing_markers_fail(tmp_path: Path) -> None:
    assert main(["--check", "--root", str(_root(tmp_path, "# no block\n"))]) == 1
