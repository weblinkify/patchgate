from pathlib import Path

from patchgate.export.rules import ALWAYS_ON, RULEBOOK
from scripts import rules_doc


def test_write_then_check_passes(tmp_path: Path) -> None:
    assert rules_doc.main(["--write", "--root", str(tmp_path)]) == 0
    assert rules_doc.main(["--check", "--root", str(tmp_path)]) == 0


def test_hand_edited_or_missing_page_fails_the_check(tmp_path: Path) -> None:
    assert rules_doc.main(["--check", "--root", str(tmp_path)]) == 1
    rules_doc.main(["--write", "--root", str(tmp_path)])
    page = tmp_path / "RULES.md"
    page.write_text(page.read_text().replace("40 turns", "50 turns"))
    assert rules_doc.main(["--check", "--root", str(tmp_path)]) == 1


def test_page_shows_every_rule_with_the_sentence_before_the_code_name(tmp_path: Path) -> None:
    rules_doc.main(["--write", "--root", str(tmp_path)])
    lines = (tmp_path / "RULES.md").read_text().splitlines()
    for rule in RULEBOOK.values():
        row = next(line for line in lines if f'id="{rule.code.lower()}"' in line)
        assert row.index(rule.rule) < row.index(f"`{rule.code}`")
    for item in ALWAYS_ON:
        row = next(line for line in lines if f'id="{item.id}"' in line)
        assert item.rule.removeprefix(item.title + ".").strip() in row
        assert f"**{item.title}.**" in row
        assert item.limit is None or item.limit in row
