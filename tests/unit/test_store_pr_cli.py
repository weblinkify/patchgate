from __future__ import annotations

from pathlib import Path

import pytest
from typer.testing import CliRunner

from patchgate.audit.log import AuditLog
from patchgate.audit.tracing import configure_tracing, tracer
from patchgate.cli import app
from patchgate.config import Settings
from patchgate.domain.run import Approver
from patchgate.domain.states import RunState
from patchgate.domain.verdicts import ReasonCode
from patchgate.gates.checks import GateResult
from patchgate.workflows.pr import build_pr_body, pr_title
from patchgate.workflows.store import RunMeta, RunRecord, RunStore
from tests.unit.factories import make_plan, make_run


def _record(state: str = "awaiting") -> RunRecord:
    run = make_run("run-abc")
    run.set_plan(make_plan())
    run.advance(RunState.AWAITING_APPROVAL)
    if state == "approved":
        assert run.plan_sha is not None
        run.approve(run.plan_sha, Approver(name="dana", kind="person"))
    meta = RunMeta(source_repo="/r", provider="scripted", model="scripted-v1", branch="patchgate/run-abc")
    meta.criteria_rows = {"AC-001": ["Ns.Tests.Class.Works"], "AC-002": []}
    meta.gate_results = [GateResult(name="tests", passed=True, detail="3 tests passed")]
    return RunRecord(run=run, meta=meta)


def test_store_round_trip(tmp_path: Path) -> None:
    store = RunStore(tmp_path)
    record = _record()
    store.save(record)
    assert store.exists("run-abc")
    assert store.load("run-abc") == record
    assert not list(tmp_path.rglob("*.tmp"))


@pytest.mark.parametrize("bad", ["../x", "A", "", "a/b", "x" * 80])
def test_store_rejects_bad_run_ids(tmp_path: Path, bad: str) -> None:
    with pytest.raises(ValueError, match="invalid run id"):
        RunStore(tmp_path).run_dir(bad)


def test_store_missing_run(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        RunStore(tmp_path).load("nope-run")


def test_pr_body_maps_criteria_and_labels_mode() -> None:
    record = _record("approved")
    body = build_pr_body(record, "f" * 64)
    assert pr_title(record) == "PatchGate: Spec 900: Example"
    assert "Scripted run" in body
    assert "| AC-001 | The first thing works. | `Class.Works` |" in body
    assert "| AC-002 | The second thing works. | none |" in body
    assert "approved by `dana` (person)" in body
    assert "f" * 64 in body


def test_pr_body_needs_an_approval() -> None:
    with pytest.raises(ValueError, match="approved plan"):
        build_pr_body(_record(), "x")


def test_settings_from_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-test-value-123")
    monkeypatch.setenv("PATCHGATE_RUNS_DIR", "/tmp/runs")
    settings = Settings.from_env()
    assert settings.known_secrets() == ["sk-ant-test-value-123"]
    assert "sk-ant" not in repr(settings)
    monkeypatch.delenv("ANTHROPIC_API_KEY")
    assert Settings.from_env().known_secrets() == []


runner = CliRunner()


def test_cli_status_shows_approval_command(tmp_path: Path) -> None:
    RunStore(tmp_path).save(_record())
    result = runner.invoke(app, ["status", "run-abc", "--runs-dir", str(tmp_path)])
    assert result.exit_code == 0
    assert "AWAITING_APPROVAL" in result.stdout
    assert "patchgate approve run-abc --plan-sha" in result.stdout


def test_cli_status_of_blocked_run_shows_reason(tmp_path: Path) -> None:
    record = _record()
    record.run.block(ReasonCode.PROTECTED_FILE, ".github/workflows/ci.yml is protected")
    RunStore(tmp_path).save(record)
    result = runner.invoke(app, ["status", "run-abc", "--runs-dir", str(tmp_path)])
    assert "PROTECTED_FILE" in result.stdout


def test_cli_approve_then_status_says_approved(tmp_path: Path) -> None:
    record = _record()
    RunStore(tmp_path).save(record)
    sha = record.run.plan_sha or ""
    approved = runner.invoke(
        app, ["approve", "run-abc", "--plan-sha", sha, "--approver", "dana", "--runs-dir", str(tmp_path)]
    )
    assert approved.exit_code == 0, approved.stdout
    assert RunStore(tmp_path).load("run-abc").run.approval is not None
    assert "Approved" in runner.invoke(app, ["status", "run-abc", "--runs-dir", str(tmp_path)]).stdout


def test_cli_approve_with_wrong_hash_fails(tmp_path: Path) -> None:
    RunStore(tmp_path).save(_record())
    result = runner.invoke(
        app, ["approve", "run-abc", "--plan-sha", "0" * 64, "--approver", "d", "--runs-dir", str(tmp_path)]
    )
    assert result.exit_code == 1


def test_cli_reject_returns_to_planned(tmp_path: Path) -> None:
    RunStore(tmp_path).save(_record())
    result = runner.invoke(
        app,
        [
            "reject",
            "run-abc",
            "--comment",
            "smaller",
            "--approver",
            "d",
            "--automated-test",
            "--runs-dir",
            str(tmp_path),
        ],
    )
    assert result.exit_code == 0
    assert RunStore(tmp_path).load("run-abc").run.state is RunState.PLANNED


def test_cli_audit_verify(tmp_path: Path) -> None:
    path = tmp_path / "audit.jsonl"
    AuditLog(path).append("run_started", {"x": 1})
    assert runner.invoke(app, ["audit", "verify", "--file", str(path)]).exit_code == 0
    path.write_text(path.read_text().replace('"x": 1', '"x": 2'))
    broken = runner.invoke(app, ["audit", "verify", "--file", str(path)])
    assert broken.exit_code == 1


def test_cli_unknown_run_is_an_error(tmp_path: Path) -> None:
    assert runner.invoke(app, ["status", "no-such-run", "--runs-dir", str(tmp_path)]).exit_code == 1


def test_cli_anthropic_provider_without_build_is_refused(tmp_path: Path) -> None:
    from patchgate.cli import _provider_factory  # noqa: PLC0415

    record = _record()
    record.meta.provider = "anthropic"
    factory = _provider_factory(Settings())
    with pytest.raises(Exception, match="not built yet"):
        factory(record, tmp_path)  # type: ignore[operator]


def test_tracing_can_be_configured_once() -> None:
    configure_tracing()
    configure_tracing(console=True)  # second call is a no-op
    with tracer().start_as_current_span("x") as span:
        assert span is not None


def test_store_root_is_absolute(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    assert RunStore(Path("runs")).root == (tmp_path / "runs").resolve()


def test_cli_export_evals_index_and_schema(tmp_path: Path) -> None:
    import json  # noqa: PLC0415

    results = {
        "provider": "scripted", "model": "scripted-v1", "date": "d", "commit": "c", "inputs_hash": "h", "repeats": 1,
        "categories": {"unclear": {"passed": 1, "total": 1, "rate": 1.0}},
        "cases": [{"id": "u", "category": "unclear", "runs": [{"passed": True, "why": "asked"}]}],
    }  # fmt: skip
    (tmp_path / "results.json").write_text(json.dumps(results))
    data = tmp_path / "data"
    out = runner.invoke(
        app, ["export", "evals", "--results", str(tmp_path / "results.json"), "--out", str(data / "evals.json")]
    )
    assert out.exit_code == 0, out.stdout
    assert runner.invoke(app, ["export", "index", str(data)]).exit_code == 0
    index = json.loads((data / "index.json").read_text())
    assert index["entries"] == [
        {
            "file": "evals.json",
            "kind": "evals",
            "title": "Evals (scripted)",
            "state": None,
            "summary": None,
            "group": None,
            "conflict": None,
        }
    ]
    assert runner.invoke(app, ["export", "schema", "--out", str(tmp_path / "s.json")]).exit_code == 0


def test_cli_export_refuses_a_document_with_a_secret(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import json  # noqa: PLC0415

    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-known-value-123456")
    results = {
        "provider": "scripted", "model": "sk-ant-known-value-123456", "date": "d", "commit": "c", "inputs_hash": "h",
        "repeats": 1, "categories": {}, "cases": [],
    }  # fmt: skip
    (tmp_path / "r.json").write_text(json.dumps(results))
    out = runner.invoke(
        app, ["export", "evals", "--results", str(tmp_path / "r.json"), "--out", str(tmp_path / "e.json")]
    )
    assert out.exit_code == 1
    assert not (tmp_path / "e.json").exists()
