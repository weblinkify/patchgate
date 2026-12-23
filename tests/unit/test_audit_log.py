"""The audit log is hash-chained: any edit, deletion, insertion or reordering is detected."""

import json
from pathlib import Path

import pytest

from patchgate.audit.log import GENESIS, AuditLog, verify


def _log(tmp_path: Path, n: int = 4) -> Path:
    path = tmp_path / "audit.jsonl"
    log = AuditLog(path)
    for i in range(n):
        log.append("tool_call", {"tool": "read_file", "i": i})
    return path


def _lines(path: Path) -> list[str]:
    return path.read_text().splitlines()


def test_untouched_log_verifies(tmp_path: Path) -> None:
    result = verify(_log(tmp_path))
    assert result.ok
    assert result.entries == 4


def test_first_entry_links_to_genesis(tmp_path: Path) -> None:
    first = json.loads(_lines(_log(tmp_path))[0])
    assert first["prev"] == GENESIS
    assert first["seq"] == 0


def test_edited_entry_is_detected(tmp_path: Path) -> None:
    path = _log(tmp_path)
    lines = _lines(path)
    entry = json.loads(lines[1])
    entry["data"]["tool"] = "write_file"
    lines[1] = json.dumps(entry)
    path.write_text("\n".join(lines) + "\n")
    result = verify(path)
    assert not result.ok
    assert result.first_bad == 1


def test_deleted_entry_is_detected(tmp_path: Path) -> None:
    path = _log(tmp_path)
    lines = _lines(path)
    del lines[1]
    path.write_text("\n".join(lines) + "\n")
    assert verify(path).first_bad == 1


def test_reordered_entries_are_detected(tmp_path: Path) -> None:
    path = _log(tmp_path)
    lines = _lines(path)
    lines[1], lines[2] = lines[2], lines[1]
    path.write_text("\n".join(lines) + "\n")
    assert not verify(path).ok


def test_rehashed_forgery_still_breaks_the_chain(tmp_path: Path) -> None:
    """An attacker who edits an entry and recomputes its own hash still breaks the next link."""
    path = _log(tmp_path)
    lines = _lines(path)
    entry = json.loads(lines[1])
    entry["data"]["tool"] = "write_file"
    entry["hash"] = AuditLog.compute_hash({k: v for k, v in entry.items() if k != "hash"})
    lines[1] = json.dumps(entry)
    path.write_text("\n".join(lines) + "\n")
    assert verify(path).first_bad == 2


def test_truncated_tail_is_not_detectable_without_an_anchor(tmp_path: Path) -> None:
    """Known limit, written down in the threat model: dropping the last entries keeps a valid chain."""
    path = _log(tmp_path)
    path.write_text("\n".join(_lines(path)[:2]) + "\n")
    assert verify(path).ok
    assert verify(path, expected_head=json.loads(_lines(_log(tmp_path / "x", 4))[-1])["hash"]).ok is False


def test_garbage_line_is_detected(tmp_path: Path) -> None:
    path = _log(tmp_path)
    path.write_text(path.read_text() + "not json\n")
    assert verify(path).first_bad == 4


def test_reopened_log_continues_the_chain(tmp_path: Path) -> None:
    path = _log(tmp_path, 2)
    AuditLog(path).append("approval", {"plan_sha": "abc"})
    result = verify(path)
    assert result.ok
    assert result.entries == 3


def test_secrets_are_redacted_before_writing(tmp_path: Path) -> None:
    path = tmp_path / "audit.jsonl"
    key = "sk-ant-api03-" + "Z" * 40
    AuditLog(path, known_secrets=["very-private-value-1"]).append(
        "model_call", {"prompt": f"use {key} and very-private-value-1"}
    )
    text = path.read_text()
    assert key not in text
    assert "very-private-value-1" not in text
    assert verify(path).ok


def test_missing_file_fails_verification(tmp_path: Path) -> None:
    assert not verify(tmp_path / "nope.jsonl").ok


@pytest.mark.parametrize("kind", ["", "x" * 65, "has space"])
def test_bad_kind_is_rejected(tmp_path: Path, kind: str) -> None:
    with pytest.raises(ValueError, match="kind"):
        AuditLog(tmp_path / "a.jsonl").append(kind, {})
