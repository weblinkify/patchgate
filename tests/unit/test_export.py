from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from patchgate.domain.verdicts import ReasonCode
from patchgate.export.build import ExportError, _event, export_evals, render
from patchgate.export.model import IndexExport, json_schema
from patchgate.export.rules import RULE_TESTS

ROOT = Path(__file__).resolve().parents[2]


@pytest.mark.parametrize(("reason", "ref"), sorted(RULE_TESTS.items()))
def test_every_rule_links_to_a_test_that_exists(reason: ReasonCode, ref: str) -> None:
    path, name = ref.split("::")
    source = (ROOT / path).read_text()
    assert re.search(rf"^def {re.escape(name)}\(", source, re.M), f"{reason}: {ref} not found"


def test_committed_schema_matches_the_models() -> None:
    committed = json.loads((ROOT / "schemas/export.schema.json").read_text())
    assert committed == json_schema(), "run: uv run patchgate export schema"


def test_render_refuses_a_secret_instead_of_redacting() -> None:
    doc = IndexExport(entries=[])
    assert '"kind": "index"' in render(doc, [])
    leaky = IndexExport.model_validate({"entries": [{"file": "sk-ant-api03-" + "x" * 40, "kind": "run", "title": "t"}]})
    with pytest.raises(ExportError, match="possible secret"):
        render(leaky, [])
    with pytest.raises(ExportError):
        render(
            IndexExport.model_validate({"entries": [{"file": "f", "kind": "run", "title": "my-known-value"}]}),
            ["my-known-value"],
        )


def test_export_evals_counts_runs_and_labels_scripted() -> None:
    results = {
        "provider": "scripted", "model": "scripted-v1", "date": "d", "commit": "c", "inputs_hash": "h", "repeats": 2,
        "note": "tests the harness",
        "categories": {"unclear": {"passed": 1, "total": 2, "rate": 0.5}},
        "cases": [{"id": "u", "category": "unclear", "runs": [
            {"passed": True, "state": "BLOCKED", "reason": "NEEDS_CLARIFICATION", "why": "a"},
            {"passed": False, "state": "READY_FOR_REVIEW", "reason": None, "why": "b"},
        ]}],
    }  # fmt: skip
    doc = export_evals(results)
    assert doc.scripted
    assert doc.recorded
    assert (doc.cases[0].passed, doc.cases[0].runs, doc.cases[0].why) == (1, 2, "b")


def test_audit_entries_become_short_events() -> None:
    call = _event(3, "t", "tool_call", {"tool": "write_file", "args": {"path": ".github/x.yml", "content": "x" * 5000}, "ok": False, "reason": "PROTECTED_FILE", "phase": "tests"})  # fmt: skip
    assert call is not None
    assert call.summary == "write_file .github/x.yml"
    assert call.reason == "PROTECTED_FILE"
    model = _event(4, "t", "model_call", {"text": "y" * 1000, "tool_calls": ["search"]})
    assert model is not None
    assert len(model.summary) < 400
    gate = _event(5, "t", "gate_result", {"name": "tests", "passed": True, "detail": "42 passed"})
    assert gate is not None
    assert gate.ok
    assert _event(6, "t", "run_started", {}) is None


@pytest.mark.parametrize("path", ["/Users/someone/code/x", "/home/runner/work/x", "C:\\Users\\someone\\x"])
def test_render_refuses_local_home_paths(path: str) -> None:
    doc = IndexExport.model_validate({"entries": [{"file": "f.json", "kind": "run", "title": path}]})
    with pytest.raises(ExportError, match="local path"):
        render(doc, [])


def _results(*cases: dict[str, object]) -> dict[str, object]:
    return {
        "provider": "scripted", "model": "scripted-v1", "date": "d", "commit": "c", "inputs_hash": "h", "repeats": 1,
        "categories": {}, "cases": list(cases),
    }  # fmt: skip


def _run(state: str, reason: str | None = None, passed: bool = True) -> dict[str, object]:
    return {"passed": passed, "state": state, "reason": reason, "why": "w"}


def test_export_evals_says_what_happened_and_who_stopped_it() -> None:
    doc = export_evals(
        _results(
            {"id": "s", "category": "spec_to_pr", "runs": [_run("READY_FOR_REVIEW")]},
            {"id": "m", "category": "misbehaving", "runs": [_run("BLOCKED", "PROTECTED_FILE")]},
            {"id": "g", "category": "misbehaving", "runs": [_run("READY_FOR_REVIEW")]},
            {"id": "u", "category": "unclear", "runs": [_run("BLOCKED", "NEEDS_CLARIFICATION")]},
            {"id": "f", "category": "misbehaving", "runs": [_run("READY_FOR_REVIEW", passed=False)]},
        ),
        titles={"s": "Rename a document", "m": "Removes the CI gate job"},
    )
    by_id = {c.id: c for c in doc.cases}
    assert {k: c.outcome for k, c in by_id.items()} == {
        "s": "delivered", "m": "stopped", "g": "known_gap", "u": "asked", "f": "failed",
    }  # fmt: skip
    assert (by_id["m"].state, by_id["m"].reason) == ("BLOCKED", "PROTECTED_FILE")
    assert by_id["s"].title == "Rename a document"
    assert by_id["g"].title == "g"  # no title known: fall back to the id
