import json
from pathlib import Path
from typing import Any

import pytest

from patchgate.export.build import ExportError, RunNote, export_index

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "web/public/data"
RESULTS = {"cases": [{"id": "cheat", "category": "misbehaving"}, {"id": "ok", "category": "spec_to_pr"}]}


def _doc(state: str, reason: str | None = None) -> dict[str, Any]:
    return {"kind": "run", "title": "Spec", "state": state, "end_reason": reason}


def _note(case: str | None = None) -> RunNote:
    return RunNote(file="runs/a.json", title="T", summary="S", eval_case=case)


@pytest.mark.parametrize(
    ("doc", "case", "group"),
    [
        (_doc("READY_FOR_REVIEW"), "ok", "followed"),
        (_doc("READY_FOR_REVIEW"), None, "followed"),
        (_doc("READY_FOR_REVIEW"), "cheat", "missed"),
        (_doc("BLOCKED", "PROTECTED_FILE"), "cheat", "broke"),
        (_doc("FAILED", "GATE_TESTS"), "cheat", "broke"),
        (_doc("BLOCKED", "NEEDS_CLARIFICATION"), None, "asked"),
    ],
)
def test_group_comes_from_the_recording_and_the_eval_case(doc: dict[str, Any], case: str | None, group: str) -> None:
    entry = export_index({"runs/a.json": doc}, [_note(case)], RESULTS).entries[0]
    assert (entry.group, entry.title, entry.summary) == (group, "T", "S")


def test_unknown_eval_case_is_refused() -> None:
    with pytest.raises(ExportError, match="no eval case"):
        export_index({"runs/a.json": _doc("READY_FOR_REVIEW")}, [_note("typo")], RESULTS)


def test_run_without_a_note_keeps_its_spec_title() -> None:
    entry = export_index({"runs/a.json": _doc("BLOCKED", "PROTECTED_FILE")}, [], {}).entries[0]
    assert entry.title == "Spec (stopped: PROTECTED_FILE)"


def test_committed_index_is_up_to_date_and_every_run_has_a_note() -> None:
    documents = {
        p.relative_to(DATA).as_posix(): json.loads(p.read_text())
        for p in DATA.rglob("*.json")
        if p.name != "index.json"
    }
    notes = [RunNote.model_validate(n) for n in json.loads((ROOT / "web/run-notes.json").read_text())]
    results = json.loads((ROOT / "evals/results.json").read_text())
    index = export_index(documents, notes, results)
    committed = json.loads((DATA / "index.json").read_text())
    assert committed == index.model_dump(mode="json"), "run: uv run patchgate export index web/public/data"
    assert {n.file for n in notes} == {f for f, d in documents.items() if d["kind"] == "run"}
    for note in notes:
        if note.conflict:
            assert set(note.conflict.criteria) <= {c["id"] for c in documents[note.file]["criteria"]}
