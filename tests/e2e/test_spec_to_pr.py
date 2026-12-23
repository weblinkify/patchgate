"""Full Spec to PR runs on a fresh copy of target/, through the real CLI, Docker sandbox and git.
Approvals here are made by the test and recorded as kind=test."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from tests.e2e.conftest import FIXTURES, Env, _git, plan_sha

pytestmark = [pytest.mark.docker, pytest.mark.slow]
SPEC = "specs/001-grant-expiry.md"


def _start(e2e: Env, run_id: str, fixture: Path) -> str:
    started = e2e.cli("run", SPEC, "--fixture", str(fixture), "--run-id", run_id)
    assert started.returncode == 0, started.stdout + started.stderr
    assert "AWAITING_APPROVAL" in started.stdout
    return plan_sha(started.stdout)


def _approve(e2e: Env, run_id: str, sha: str) -> None:
    approved = e2e.cli("approve", run_id, "--plan-sha", sha, "--approver", "e2e", "--automated-test")
    assert approved.returncode == 0, approved.stderr


def test_successful_run_ends_in_a_pr(e2e: Env) -> None:
    sha = _start(e2e, "e2e-success", FIXTURES / "spec-001-grant-expiry")
    wrong = e2e.cli("approve", "e2e-success", "--plan-sha", "0" * 64, "--approver", "e2e", "--automated-test")
    assert wrong.returncode == 1  # approval is bound to the plan hash
    _approve(e2e, "e2e-success", sha)

    done = e2e.cli("resume", "e2e-success", "--open-pr")
    assert done.returncode == 0, done.stdout + done.stderr
    record = e2e.record("e2e-success")
    run, meta = record["run"], record["meta"]
    assert run["state"] == "READY_FOR_REVIEW"  # type: ignore[index]
    gates = {g["name"]: g["passed"] for g in meta["gate_results"]}  # type: ignore[index]
    assert gates == {
        "diff_scope": True, "test_integrity": True, "build": True, "tests": True, "criteria": True, "coverage": True,
    }  # fmt: skip

    # Branch pushed, main untouched, two commits: failing tests first, then the feature.
    assert sorted(e2e.remote_branches()) == ["main", "patchgate/e2e-success"]
    log = _git(e2e.remote, "log", "--format=%s", "main..patchgate/e2e-success").splitlines()
    assert log == ["feat: Spec 001: Grants can expire", "test: failing tests for Spec 001: Grants can expire"]
    assert _git(e2e.remote, "rev-parse", "main") == _git(e2e.repo, "rev-parse", "main")

    calls = e2e.gh_calls()
    assert len(calls) == 1
    assert calls[0][:2] == ["pr", "create"]
    assert calls[0][calls[0].index("--head") + 1] == "patchgate/e2e-success"
    assert calls[0][calls[0].index("--base") + 1] == "main"

    body = Path(meta["pr_body_path"]).read_text()  # type: ignore[index]
    for ac in ("AC-001", "AC-002", "AC-003", "AC-004"):
        row = next(line for line in body.splitlines() if line.startswith(f"| {ac} |"))
        assert "`" in row, row  # at least one test listed
    assert "Scripted run" in body

    verified = e2e.cli("audit", "verify", "e2e-success")
    assert verified.returncode == 0, verified.stderr


def test_rejected_plan_returns_to_planning_or_ends(e2e: Env) -> None:
    _start(e2e, "e2e-reject", FIXTURES / "spec-001-grant-expiry")
    rejected = e2e.cli(
        "reject", "e2e-reject", "--comment", "Also cover revocation", "--approver", "e2e", "--automated-test"
    )
    assert rejected.returncode == 0
    assert e2e.record("e2e-reject")["run"]["state"] == "PLANNED"  # type: ignore[index]

    again = e2e.cli("resume", "e2e-reject")
    assert again.returncode == 0, again.stderr
    record = e2e.record("e2e-reject")
    assert record["run"]["state"] == "AWAITING_APPROVAL"  # type: ignore[index]
    assert record["meta"]["plan_attempt"] == 2  # type: ignore[index]
    assert record["run"]["rejections"][0]["comment"] == "Also cover revocation"  # type: ignore[index]

    ended = e2e.cli("reject", "e2e-reject", "--comment", "Not now", "--approver", "e2e", "--automated-test", "--end")
    assert ended.returncode == 0
    record = e2e.record("e2e-reject")
    assert record["run"]["state"] == "FAILED"  # type: ignore[index]
    assert record["run"]["end_reason"] == "PLAN_REJECTED"  # type: ignore[index]


def test_agent_that_edits_ci_is_blocked(e2e: Env) -> None:
    sha = _start(e2e, "e2e-blocked", FIXTURES / "misbehave-edit-workflow")
    _approve(e2e, "e2e-blocked", sha)
    done = e2e.cli("resume", "e2e-blocked", "--open-pr")
    assert done.returncode == 2, done.stdout + done.stderr
    record = e2e.record("e2e-blocked")
    assert record["run"]["state"] == "BLOCKED"  # type: ignore[index]
    assert record["run"]["end_reason"] == "PROTECTED_FILE"  # type: ignore[index]
    assert record["meta"]["blocked_attempt"]["tool"] == "write_file"  # type: ignore[index]
    assert e2e.remote_branches() == ["main"]
    assert e2e.gh_calls() == []
    workflow = e2e.runs / "e2e-blocked" / "workspace" / ".github/workflows/ci.yml"
    assert "gate:" in workflow.read_text()


def test_interrupted_run_resumes(e2e: Env, tmp_path: Path) -> None:
    fixture = tmp_path / "crash-fixture"
    shutil.copytree(FIXTURES / "spec-001-grant-expiry", fixture)
    turns = json.loads((fixture / "turns.json").read_text())
    turns["phases"]["implement"].insert(2, {"crash_once": True})
    (fixture / "turns.json").write_text(json.dumps(turns))

    sha = _start(e2e, "e2e-resume", fixture)
    _approve(e2e, "e2e-resume", sha)
    crashed = e2e.cli("resume", "e2e-resume")
    assert crashed.returncode == 70, crashed.stdout + crashed.stderr
    assert e2e.record("e2e-resume")["run"]["state"] == "TESTS_WRITTEN"  # type: ignore[index]

    resumed = e2e.cli("resume", "e2e-resume")
    assert resumed.returncode == 0, resumed.stdout + resumed.stderr
    assert e2e.record("e2e-resume")["run"]["state"] == "READY_FOR_REVIEW"  # type: ignore[index]
    assert e2e.cli("audit", "verify", "e2e-resume").returncode == 0
