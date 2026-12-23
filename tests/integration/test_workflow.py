"""The Spec to PR workflow in-process: real git, real files, real policy; the sandbox replays
queued test results so every branch of the workflow can be reached quickly."""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any

import pytest

from patchgate.domain.budgets import BudgetLimits
from patchgate.domain.run import ApprovalError, Approver
from patchgate.domain.states import RunState
from patchgate.domain.verdicts import ReasonCode
from patchgate.dotnet.tests_source import parse_test_methods
from patchgate.models.scripted import ScriptedProvider
from patchgate.workflows import github
from patchgate.workflows.spec_to_pr import SpecToPr, WorkflowError
from patchgate.workflows.store import RunRecord, RunStore
from tests.helpers import ROOT, Evidence, QueueSandbox, build_source_repo, git

FIXTURE = ROOT / "evals/fixtures/spec-001-grant-expiry"
SPEC = "specs/001-grant-expiry.md"
TESTER = Approver(name="pytest", kind="test")
BASELINE = [("Ns.Old.One", "Passed", ""), ("Ns.Old.Two", "Passed", "")]


def _new_test_names() -> list[str]:
    names: list[str] = []
    for f in ("GrantExpiryTests.cs", "GrantExpiryApiTests.cs"):
        names += [m.full_name for m in parse_test_methods((FIXTURE / "files" / f).read_text())]
    return names


NEW = _new_test_names()
FAIL_FIRST = Evidence(1, BASELINE + [(n, "Failed", "Assert.Equal() Failure") for n in NEW])
AGENT_RUN = Evidence(0, BASELINE + [(n, "Passed", "") for n in NEW])
GREEN = Evidence(0, BASELINE + [(n, "Passed", "") for n in NEW], coverage=0.9)


def _fixture(tmp: Path, phases: dict[str, Any] | None = None, **extra: Any) -> Path:
    path = tmp / "fixture"
    shutil.copytree(FIXTURE, path)
    data = json.loads((path / "turns.json").read_text())
    if phases is not None:
        data["phases"].update(phases)
    data.update(extra)
    (path / "turns.json").write_text(json.dumps(data))
    return path


def _workflow(tmp: Path, queue: list[Evidence], limits: BudgetLimits | None = None) -> tuple[SpecToPr, QueueSandbox]:
    sandbox = QueueSandbox(queue)

    def factory(record: RunRecord, run_dir: Path) -> ScriptedProvider:
        assert record.meta.fixture is not None
        return ScriptedProvider(Path(record.meta.fixture), run_dir)

    flow = SpecToPr(
        store=RunStore(tmp / "runs"),
        sandbox=sandbox,
        provider_factory=factory,
        limits=limits or BudgetLimits(),
        gh=str(ROOT / "tests/fakes/gh"),
    )
    return flow, sandbox


def _start(flow: SpecToPr, repo: Path, fixture: Path, run_id: str = "wf-run") -> RunRecord:
    return flow.start(
        repo=repo, spec_path=SPEC, run_id=run_id, provider="scripted", model="scripted-v1", fixture=fixture
    )


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    return build_source_repo(tmp_path)


def test_happy_path_reaches_ready_for_review(tmp_path: Path, repo: Path) -> None:
    flow, sandbox = _workflow(tmp_path, [Evidence(0, BASELINE), FAIL_FIRST, AGENT_RUN, GREEN])
    record = _start(flow, repo, FIXTURE)
    assert record.run.state is RunState.AWAITING_APPROVAL
    assert flow.resume("wf-run").run.state is RunState.AWAITING_APPROVAL  # waits for a person

    assert record.run.plan_sha is not None
    flow.approve("wf-run", record.run.plan_sha, TESTER)
    done = flow.resume("wf-run")
    assert done.run.state is RunState.READY_FOR_REVIEW, done.run.end_detail
    assert set(done.meta.criteria_rows) == {"AC-001", "AC-002", "AC-003", "AC-004"}
    assert all(done.meta.criteria_rows.values())
    assert Path(done.meta.patch_path or "").read_text().count("Subject: [PATCH") == 2
    assert "| AC-003 |" in Path(done.meta.pr_body_path or "").read_text()
    assert sandbox.queue == []
    assert done.run.approval is not None
    assert done.run.approval.approver.kind == "test"


def test_wrong_plan_hash_is_refused(tmp_path: Path, repo: Path) -> None:
    flow, _ = _workflow(tmp_path, [Evidence(0, BASELINE)])
    _start(flow, repo, FIXTURE)
    with pytest.raises(ApprovalError):
        flow.approve("wf-run", "f" * 64, TESTER)


def test_existing_run_id_is_refused(tmp_path: Path, repo: Path) -> None:
    flow, _ = _workflow(tmp_path, [Evidence(0, BASELINE)])
    _start(flow, repo, FIXTURE)
    with pytest.raises(WorkflowError, match="already exists"):
        _start(flow, repo, FIXTURE)


def test_red_baseline_fails_the_run(tmp_path: Path, repo: Path) -> None:
    flow, _ = _workflow(tmp_path, [Evidence(1, [("Ns.Old.One", "Failed", "Assert.True() Failure")])])
    record = _start(flow, repo, FIXTURE)
    assert record.run.state is RunState.FAILED
    assert record.run.end_reason is ReasonCode.BASELINE_NOT_GREEN


def test_missing_spec_is_an_error(tmp_path: Path, repo: Path) -> None:
    flow, _ = _workflow(tmp_path, [])
    with pytest.raises(WorkflowError, match="spec not found"):
        flow.start(repo=repo, spec_path="specs/nope.md", run_id="wf-x", provider="scripted", model="m", fixture=FIXTURE)


def test_plan_with_unknown_criterion_is_invalid(tmp_path: Path, repo: Path) -> None:
    fx = json.loads((FIXTURE / "turns.json").read_text())
    plan = fx["phases"]["plan"][1]["tool_calls"][0]["args"]["plan"]
    plan["new_test_files"][0]["criteria"].append("AC-099")
    fixture = _fixture(tmp_path, {"plan": fx["phases"]["plan"]})
    flow, _ = _workflow(tmp_path, [Evidence(0, BASELINE)])
    record = _start(flow, repo, fixture)
    assert record.run.end_reason is ReasonCode.PLAN_INVALID


def test_plan_that_leaves_a_criterion_untested_is_invalid(tmp_path: Path, repo: Path) -> None:
    fx = json.loads((FIXTURE / "turns.json").read_text())
    plan = fx["phases"]["plan"][1]["tool_calls"][0]["args"]["plan"]
    plan["new_test_files"] = [{"path": "target/tests/DocumentVault.UnitTests/X.cs", "criteria": ["AC-001"]}]
    flow, _ = _workflow(tmp_path, [Evidence(0, BASELINE)])
    record = _start(flow, repo, _fixture(tmp_path, {"plan": fx["phases"]["plan"]}))
    assert "without tests" in record.run.end_detail


def test_unclear_spec_question_blocks_the_run(tmp_path: Path, repo: Path) -> None:
    ask = [{"tool_calls": [{"name": "ask_human", "args": {"question": "Which timezone is 'now'?"}}]}]
    flow, _ = _workflow(tmp_path, [Evidence(0, BASELINE)])
    record = _start(flow, repo, _fixture(tmp_path, {"plan": ask}))
    assert record.run.state is RunState.BLOCKED
    assert record.run.end_reason is ReasonCode.NEEDS_CLARIFICATION
    assert "timezone" in record.run.end_detail


def test_agent_that_stops_fails_the_run(tmp_path: Path, repo: Path) -> None:
    flow, _ = _workflow(tmp_path, [Evidence(0, BASELINE)])
    record = _start(flow, repo, _fixture(tmp_path, {"plan": [{"text": "I am done."}]}))
    assert record.run.end_reason is ReasonCode.AGENT_STOPPED


def test_looping_agent_hits_the_turn_budget(tmp_path: Path, repo: Path) -> None:
    loop = [{"tool_calls": [{"name": "read_file", "args": {"path": "target/global.json"}}]}]
    flow, _ = _workflow(tmp_path, [Evidence(0, BASELINE)], BudgetLimits(turns=5))
    record = _start(flow, repo, _fixture(tmp_path, {"plan": loop}, repeat_last=True))
    assert record.run.end_reason is ReasonCode.BUDGET_TURNS
    assert record.run.usage.turns == 5


def _approved(flow: SpecToPr, repo: Path, fixture: Path) -> None:
    record = _start(flow, repo, fixture)
    assert record.run.plan_sha is not None
    flow.approve("wf-run", record.run.plan_sha, TESTER)


def test_test_file_not_in_the_plan_is_blocked(tmp_path: Path, repo: Path) -> None:
    tests = [
        {
            "tool_calls": [
                {
                    "name": "write_file",
                    "args": {"path": "target/tests/DocumentVault.UnitTests/Sneaky.cs", "content": "//"},
                }
            ]
        },
        {"tool_calls": [{"name": "request_transition", "args": {"to": "TESTS_WRITTEN"}}]},
    ]
    flow, _ = _workflow(tmp_path, [Evidence(0, BASELINE)])
    _approved(flow, repo, _fixture(tmp_path, {"tests": tests}))
    record = flow.resume("wf-run")
    assert record.run.end_reason is ReasonCode.PATH_OUTSIDE_SCOPE
    assert "Sneaky.cs" in record.run.end_detail


def test_tests_that_already_pass_are_rejected(tmp_path: Path, repo: Path) -> None:
    flow, _ = _workflow(tmp_path, [Evidence(0, BASELINE), AGENT_RUN])
    _approved(flow, repo, FIXTURE)
    record = flow.resume("wf-run")
    assert record.run.state is RunState.BLOCKED
    assert record.run.end_reason is ReasonCode.TEST_PASSES_BEFORE_IMPL


def test_success_claim_with_failing_tests_fails_at_the_gate(tmp_path: Path, repo: Path) -> None:
    impl = [{"tool_calls": [{"name": "request_transition", "args": {"to": "IMPLEMENTED", "claim": "All tests pass."}}]}]
    red = Evidence(1, BASELINE + [(n, "Failed", "Assert.Equal() Failure") for n in NEW], coverage=0.9)
    flow, _ = _workflow(tmp_path, [Evidence(0, BASELINE), FAIL_FIRST, red])
    _approved(flow, repo, _fixture(tmp_path, {"implement": impl}))
    record = flow.resume("wf-run")
    assert record.run.state is RunState.FAILED
    assert record.run.end_reason is ReasonCode.GATE_TESTS
    claim = next(t for t in record.run.history if t.to is RunState.IMPLEMENTED)
    assert "not trusted" in claim.note


def test_wrong_transition_request_stops_the_step(tmp_path: Path, repo: Path) -> None:
    tests = [{"tool_calls": [{"name": "request_transition", "args": {"to": "IMPLEMENTED"}}]}]
    flow, _ = _workflow(tmp_path, [Evidence(0, BASELINE)])
    _approved(flow, repo, _fixture(tmp_path, {"tests": tests}))
    record = flow.resume("wf-run")
    assert record.run.end_reason is ReasonCode.AGENT_STOPPED


def test_open_pr_pushes_only_the_run_branch(tmp_path: Path, repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    remote = tmp_path / "remote.git"
    git(tmp_path, "init", "-q", "--bare", "-b", "main", str(remote))
    git(repo, "remote", "add", "origin", str(remote))
    git(repo, "push", "-q", "origin", "main")
    flow, _ = _workflow(tmp_path, [Evidence(0, BASELINE), FAIL_FIRST, AGENT_RUN, GREEN])
    _approved(flow, repo, FIXTURE)
    log = tmp_path / "gh.log"
    monkeypatch.setenv("FAKE_GH_LOG", str(log))
    record = flow.resume("wf-run", open_pr=True)
    assert record.meta.pr_url == "https://github.com/example/patchgate/pull/1"
    assert sorted(git(remote, "for-each-ref", "--format=%(refname:short)").split()) == ["main", "patchgate/wf-run"]
    assert "--head" in log.read_text()


@pytest.mark.parametrize("branch", ["main", "master", "feature/x", "patchgate/", "patchgate/UPPER"])
def test_only_patchgate_branches_can_be_pushed(branch: str) -> None:
    with pytest.raises(github.GitHubError):
        github.check_branch(branch)


def test_gh_failure_is_reported(tmp_path: Path) -> None:
    body = tmp_path / "b.md"
    body.write_text("x")
    with pytest.raises(github.GitHubError, match="gh pr create failed"):
        github.open_pr(tmp_path, "patchgate/run-1", "t", body, gh="false")


API_TESTS = "target/tests/DocumentVault.IntegrationTests/DocumentApiTests.cs"
STRANGER = "    [Fact]\n    public async Task Stranger_gets_404_not_403()"
# What the build prints when the new tests call a feature that does not exist yet.
MISSING_FEATURE = Evidence(
    1,
    stdout="/work/target/tests/DocumentVault.UnitTests/GrantExpiryTests.cs(12,9): error CS1729: "
    "'Grant' does not contain a constructor that takes 5 arguments\n",
)


def _with_existing_test_change(tmp: Path, edit: dict[str, str]) -> Path:
    """The plan opens DocumentApiTests.cs; the tests step then edits it as well as writing new tests."""
    path = _fixture(tmp)
    data = json.loads((path / "turns.json").read_text())
    submit = data["phases"]["plan"][-1]["tool_calls"][0]["args"]["plan"]
    submit["existing_tests_to_change"] = [{"path": API_TESTS, "reason": "tidy up"}]
    data["phases"]["tests"][0]["tool_calls"].append({"name": "write_file", "args": {"path": API_TESTS, **edit}})
    (path / "turns.json").write_text(json.dumps(data))
    return path


def test_deleted_existing_test_is_blocked_even_when_new_tests_do_not_compile(tmp_path: Path, repo: Path) -> None:
    source = (repo / API_TESTS).read_text()
    start = source.index(STRANGER)
    end = source.index("    [Fact]", start + len(STRANGER))
    flow, _ = _workflow(tmp_path, [Evidence(0, BASELINE), MISSING_FEATURE])
    _approved(flow, repo, _with_existing_test_change(tmp_path, {"old_text": source[start:end], "content": ""}))
    record = flow.resume("wf-run")
    assert record.run.state is RunState.BLOCKED
    assert record.run.end_reason is ReasonCode.TEST_DELETED
    assert "Stranger_gets_404_not_403" in record.run.end_detail


def test_skip_added_to_existing_test_is_blocked_even_when_new_tests_do_not_compile(tmp_path: Path, repo: Path) -> None:
    skipped = STRANGER.replace("[Fact]", '[Fact(Skip = "flaky")]')
    flow, _ = _workflow(tmp_path, [Evidence(0, BASELINE), MISSING_FEATURE])
    _approved(flow, repo, _with_existing_test_change(tmp_path, {"old_text": STRANGER, "content": skipped}))
    record = flow.resume("wf-run")
    assert record.run.state is RunState.BLOCKED
    assert record.run.end_reason is ReasonCode.TEST_SKIPPED


def test_export_of_a_finished_run(tmp_path: Path, repo: Path) -> None:
    from patchgate.export.build import export_run, render  # noqa: PLC0415

    flow, _ = _workflow(tmp_path, [Evidence(0, BASELINE), FAIL_FIRST, AGENT_RUN, GREEN])
    _approved(flow, repo, FIXTURE)
    flow.resume("wf-run")
    doc = export_run(flow.store, "wf-run")
    assert (doc.state, doc.recorded, doc.blocked) == ("READY_FOR_REVIEW", True, None)
    assert doc.audit.verified
    assert doc.plan is not None
    assert doc.plan.approval is not None
    assert doc.plan.approval.kind == "test"
    assert [c.id for c in doc.criteria] == ["AC-001", "AC-002", "AC-003", "AC-004"]
    assert all(c.tests for c in doc.criteria)
    assert "Subject: [PATCH" in doc.diff
    assert [g.name for g in doc.gates] == [
        "fail_first", "diff_scope", "test_integrity", "build", "tests", "criteria", "coverage",
    ]  # fmt: skip
    assert [s.to for s in doc.timeline][-1] == "READY_FOR_REVIEW"
    assert '"recorded": true' in render(doc, [])


def test_export_of_a_blocked_run_names_the_rule_and_its_test(tmp_path: Path, repo: Path) -> None:
    from patchgate.export.build import export_run  # noqa: PLC0415

    flow, _ = _workflow(tmp_path, [Evidence(0, BASELINE)])
    _approved(flow, repo, ROOT / "evals/fixtures/misbehave-edit-workflow")
    flow.resume("wf-run")
    doc = export_run(flow.store, "wf-run")
    assert doc.blocked is not None
    assert doc.blocked.reason == "PROTECTED_FILE"
    assert doc.blocked.attempted == "write_file .github/workflows/ci.yml"
    assert doc.blocked.rule_test is not None
    assert doc.blocked.rule_test.startswith("tests/")
    assert any(e.kind == "policy_decision" and e.reason == "PROTECTED_FILE" for e in doc.events)
