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
        "cases": [{"id": "u", "category": "unclear", "runs": [{"passed": True, "why": "a"}, {"passed": False, "why": "b"}]}],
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
