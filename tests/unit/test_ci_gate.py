import json

import pytest

from scripts import ci_gate


def test_all_success_passes() -> None:
    assert ci_gate.verdict({"lint": {"result": "success"}, "unit": {"result": "success"}}) == (True, [])


@pytest.mark.parametrize("result", ["failure", "cancelled", "skipped", None])
def test_any_other_result_fails(result: str | None) -> None:
    ok, bad = ci_gate.verdict({"lint": {"result": "success"}, "unit": {"result": result}})
    assert not ok
    assert bad == [f"unit: {result}"]


def test_no_jobs_fails() -> None:
    assert ci_gate.verdict({}) == (False, ["no jobs to check"])


def test_main_reads_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("NEEDS_JSON", json.dumps({"lint": {"result": "skipped"}}))
    assert ci_gate.main() == 1
    monkeypatch.setenv("NEEDS_JSON", json.dumps({"lint": {"result": "success"}}))
    assert ci_gate.main() == 0
