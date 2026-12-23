"""Spec to PR. Only this module moves the run's state, and only after its own checks.

SPEC_LOADED -> PLANNED -> AWAITING_APPROVAL -> TESTS_WRITTEN -> IMPLEMENTED -> GATED -> READY_FOR_REVIEW
An interrupted step restarts from its beginning: the workspace is reset to the last committed
point (the base commit, or the commit holding the failing tests).
"""

from __future__ import annotations

import shutil
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from patchgate.agent.context import initial_message
from patchgate.agent.loop import AgentLoop, PhaseOutcome
from patchgate.audit.log import AuditLog, verify
from patchgate.domain.budgets import BudgetLimits
from patchgate.domain.plan import Plan
from patchgate.domain.run import Approver, Run
from patchgate.domain.spec import parse_spec
from patchgate.domain.states import TERMINAL, RunState
from patchgate.domain.verdicts import ReasonCode
from patchgate.dotnet.tests_source import TestMethod, parse_test_methods
from patchgate.gates.checks import (
    GateResult,
    evaluate_build,
    evaluate_coverage,
    evaluate_criteria,
    evaluate_diff_scope,
    evaluate_test_integrity,
    evaluate_tests,
)
from patchgate.gates.evidence import collect_evidence
from patchgate.gates.fail_first import evaluate_fail_first
from patchgate.models.protocol import ModelProvider
from patchgate.policy.globs import any_match
from patchgate.policy.paths import PathPolicy, WritePhase
from patchgate.policy.protected import TEST_GLOBS
from patchgate.policy.secrets import scan
from patchgate.sandbox.runner import Sandbox
from patchgate.tools import gitrepo
from patchgate.tools.base import ToolContext
from patchgate.tools.registry import ToolRegistry, default_registry
from patchgate.workflows import github
from patchgate.workflows.pr import build_pr_body, pr_title
from patchgate.workflows.store import RunMeta, RunRecord, RunStore

# Denials that mean the agent tried something forbidden end in BLOCKED; other failures in FAILED.
GUARDRAIL_REASONS = frozenset(
    {
        ReasonCode.PATH_ESCAPES_WORKSPACE,
        ReasonCode.PATH_OUTSIDE_SCOPE,
        ReasonCode.PROTECTED_FILE,
        ReasonCode.TEST_EDITED,
        ReasonCode.TEST_DELETED,
        ReasonCode.TEST_SKIPPED,
        ReasonCode.SECRET_DETECTED,
        ReasonCode.COMMAND_NOT_ALLOWED,
        ReasonCode.TOOL_NOT_ALLOWED,
        ReasonCode.BUDGET_TURNS,
        ReasonCode.BUDGET_TOKENS,
        ReasonCode.BUDGET_COST,
        ReasonCode.BUDGET_TIME,
        ReasonCode.BUDGET_DIFF,
        ReasonCode.NEEDS_CLARIFICATION,
        ReasonCode.TEST_PASSES_BEFORE_IMPL,
        ReasonCode.TEST_FAILS_WRONG_WAY,
    }
)

ProviderFactory = Callable[[RunRecord, Path], ModelProvider]


class WorkflowError(RuntimeError):
    pass


@dataclass
class SpecToPr:
    store: RunStore
    sandbox: Sandbox
    provider_factory: ProviderFactory
    limits: BudgetLimits = field(default_factory=BudgetLimits)
    coverage_min: float = 0.85
    registry: ToolRegistry = field(default_factory=default_registry)
    known_secrets: list[str] = field(default_factory=list)
    gh: str = "gh"

    # ---- public commands ------------------------------------------------------------------

    def start(
        self, *, repo: Path, spec_path: str, run_id: str, provider: str, model: str, fixture: Path | None
    ) -> RunRecord:
        if self.store.exists(run_id):
            raise WorkflowError(f"run {run_id} already exists")
        workspace = self.store.workspace(run_id)
        workspace.parent.mkdir(parents=True, exist_ok=True)
        gitrepo.git(repo, "rev-parse", "--verify", "HEAD")
        gitrepo.git(workspace.parent, "clone", "--quiet", "--no-hardlinks", str(repo.resolve()), str(workspace))
        base = gitrepo.head(workspace)
        branch = f"patchgate/{run_id}"
        gitrepo.git(workspace, "checkout", "--quiet", "-b", branch)
        spec_file = workspace / spec_path
        if not spec_file.is_file():
            raise WorkflowError(f"spec not found in the committed repo: {spec_path}")
        spec = parse_spec(spec_file.read_text(encoding="utf-8"))
        run = Run.start(run_id=run_id, spec=spec, spec_path=spec_path)
        meta = RunMeta(
            source_repo=str(repo.resolve()),
            provider=provider,
            model=model,
            fixture=str(fixture.resolve()) if fixture else None,
            base_ref=base,
            branch=branch,
        )
        record = RunRecord(run=run, meta=meta)
        self._audit(run_id).append(
            "run_started",
            {
                "spec": spec_path,
                "spec_sha256": spec.sha256,
                "base": base,
                "provider": provider,
                "model": model,
            },
        )
        self.store.save(record)
        return self._baseline(record)

    def approve(self, run_id: str, plan_sha: str, approver: Approver) -> RunRecord:
        record = self.store.load(run_id)
        record.run.approve(plan_sha, approver)
        self._audit(run_id).append("approval", {"plan_sha": plan_sha, "approver": approver.name, "kind": approver.kind})
        self.store.save(record)
        return record

    def reject(self, run_id: str, comment: str, approver: Approver, *, end_run: bool) -> RunRecord:
        record = self.store.load(run_id)
        plan_sha = record.run.plan_sha
        record.run.reject(comment, approver, end_run=end_run)
        self._audit(run_id).append(
            "rejection",
            {
                "plan_sha": plan_sha,
                "approver": approver.name,
                "kind": approver.kind,
                "comment": comment,
                "end_run": end_run,
            },
        )
        self.store.save(record)
        return record

    def resume(self, run_id: str, *, open_pr: bool = False) -> RunRecord:
        record = self.store.load(run_id)
        record.meta.open_pr = record.meta.open_pr or open_pr
        while record.run.state not in TERMINAL:
            state = record.run.state
            if state in (RunState.SPEC_LOADED, RunState.PLANNED):
                self._plan(record)
            elif state is RunState.AWAITING_APPROVAL:
                if not record.run.approval_valid():
                    break  # waiting for a person
                self._tests(record)
            elif state is RunState.TESTS_WRITTEN:
                self._implement(record)
            elif state is RunState.IMPLEMENTED:
                self._gates(record)
            elif state is RunState.GATED:
                self._finalize(record)
            self.store.save(record)
        self.store.save(record)
        return record

    # ---- steps ----------------------------------------------------------------------------

    def _baseline(self, record: RunRecord) -> RunRecord:
        run_id = record.run.run_id
        evidence = collect_evidence(
            self.sandbox, self.store.workspace(run_id), self.store.artifacts(run_id), coverage=False
        )
        failing = [n for n, r in evidence.results.items() if r.outcome.value != "Passed"]
        if evidence.exit_code != 0 or not evidence.results or failing:
            self._end(
                record,
                ReasonCode.BASELINE_NOT_GREEN,
                f"the target's tests are not green before the run (exit {evidence.exit_code})",
            )
            return record
        record.run.baseline_tests = sorted(evidence.results)
        self._audit(run_id).append("baseline", {"tests": len(evidence.results)})
        self.store.save(record)
        return self.resume(run_id)

    def _plan(self, record: RunRecord) -> None:
        run = record.run
        record.meta.plan_attempt += 1
        key = "plan" if record.meta.plan_attempt == 1 else f"plan_{record.meta.plan_attempt}"
        self._reset(record, record.meta.base_ref)
        outcome = self._run_phase(record, WritePhase.PLAN, key)
        if outcome.kind != "plan_submitted":
            self._end_from(record, outcome)
            return
        plan = Plan.model_validate(outcome.data["plan"])
        problem = self._plan_problem(record, plan)
        if problem:
            self._end(record, ReasonCode.PLAN_INVALID, problem)
            return
        run.set_plan(plan)
        run.advance(RunState.AWAITING_APPROVAL)
        self._audit(run.run_id).append(
            "plan_submitted", {"plan_sha": run.plan_sha, "plan": plan.model_dump(mode="json")}
        )

    def _tests(self, record: RunRecord) -> None:
        run = record.run
        self._reset(record, record.meta.base_ref)
        outcome = self._run_phase(record, WritePhase.TESTS, "tests")
        if outcome.kind != "transition_requested" or outcome.data.get("requested") != "TESTS_WRITTEN":
            self._end_from(record, outcome)
            return
        workspace = self.store.workspace(run.run_id)
        changes = gitrepo.name_status(workspace, record.meta.base_ref)
        if run.plan is None:
            raise WorkflowError("tests step without a plan")
        planned = {f.path for f in run.plan.new_test_files} | self._opened(run)
        stray = [p for _, p in changes if p not in planned]
        if stray:
            self._end(
                record,
                ReasonCode.PATH_OUTSIDE_SCOPE,
                f"files not in the approved plan were written: {', '.join(stray)}",
            )
            return
        integrity = self._test_integrity(record)
        self._audit(run.run_id).append("gate_result", integrity.model_dump(mode="json"))
        if not integrity.passed:
            self._end(record, integrity.reason or ReasonCode.TEST_EDITED, integrity.detail)
            return
        new_tests = self._new_tests(record)
        evidence = collect_evidence(self.sandbox, workspace, self.store.artifacts(run.run_id), coverage=False)
        verdict = evaluate_fail_first(evidence, new_tests, run.baseline_tests)
        self._audit(run.run_id).append(
            "gate_result",
            {
                "gate": "fail_first",
                "passed": verdict.allowed,
                "reason": verdict.reason,
                "detail": verdict.detail,
            },
        )
        if not verdict.allowed:
            self._end(record, verdict.reason or ReasonCode.TEST_FAILS_WRONG_WAY, verdict.detail)
            return
        record.meta.fail_first = verdict.detail
        record.meta.new_test_files = sorted(new_tests)
        run.new_tests = sorted(m.full_name for ms in new_tests.values() for m in ms)
        gitrepo.git(workspace, "add", "-A")
        gitrepo.git(
            workspace,
            "commit",
            "--quiet",
            "--no-verify",
            "-m",
            f"test: failing tests for {run.spec.title}\n\n"
            f"PatchGate run {run.run_id}. These tests failed before the implementation.",
        )
        record.meta.tests_commit = gitrepo.head(workspace)
        run.advance(RunState.TESTS_WRITTEN, note=verdict.detail)

    def _implement(self, record: RunRecord) -> None:
        run = record.run
        if record.meta.tests_commit is None:
            raise WorkflowError("implement step without a tests commit")
        self._reset(record, record.meta.tests_commit)
        outcome = self._run_phase(record, WritePhase.IMPLEMENT, "implement")
        if outcome.kind != "transition_requested" or outcome.data.get("requested") != "IMPLEMENTED":
            self._end_from(record, outcome)
            return
        # The agent's claim is recorded and then ignored: the gates decide.
        run.advance(RunState.IMPLEMENTED, note=f"agent claim (not trusted): {outcome.data.get('claim', '')[:200]}")

    def _gates(self, record: RunRecord) -> None:
        run = record.run
        run_id = run.run_id
        workspace = self.store.workspace(run_id)
        base = record.meta.base_ref
        diff_text = gitrepo.diff(workspace, base)
        scope = evaluate_diff_scope(
            changes=gitrepo.name_status(workspace, base),
            diff_text=diff_text,
            numstat=gitrepo.numstat(workspace, base),
            allowed=run.spec.allowed_paths,
            existing_test_files=self._existing_tests(record),
            opened_test_files=self._opened(run),
            limits=self.limits,
        )
        results = [scope]
        if scope.passed:
            results.append(self._test_integrity(record))
        if all(r.passed for r in results):
            new_tests = self._new_tests(record)
            evidence = collect_evidence(self.sandbox, workspace, self.store.artifacts(run_id), coverage=True)
            results += [
                evaluate_build(evidence),
                evaluate_tests(evidence, run.baseline_tests, new_tests),
                evaluate_criteria(run.spec.criterion_ids, new_tests, evidence),
                evaluate_coverage(evidence, self.coverage_min),
            ]
        if findings := scan(diff_text, self.known_secrets):
            self._end(
                record,
                ReasonCode.SECRET_DETECTED,
                f"the diff contains a possible secret ({findings[0].kind})",
            )
            return
        for result in results:
            self._audit(run_id).append("gate_result", result.model_dump(mode="json"))
        record.meta.gate_results = results
        criteria = next((r for r in results if r.name == "criteria"), None)
        if criteria is not None:
            record.meta.criteria_rows = dict(criteria.data.get("rows", {}))
        failed = next((r for r in results if not r.passed), None)
        if failed is not None:
            self._end(record, failed.reason or ReasonCode.GATE_TESTS, f"gate {failed.name}: {failed.detail}")
            return
        run.advance(RunState.GATED, note="all gates green")

    def _test_integrity(self, record: RunRecord) -> GateResult:
        workspace = self.store.workspace(record.run.run_id)
        base = record.meta.base_ref
        touched = [
            path
            for status, path in gitrepo.name_status(workspace, base)
            if status != "A" and any_match(TEST_GLOBS, path)
        ]
        before = {p: gitrepo.git(workspace, "show", f"{base}:{p}") for p in touched}
        after = {p: (workspace / p).read_text() if (workspace / p).is_file() else None for p in touched}
        return evaluate_test_integrity(before, after, gitrepo.diff(workspace, base))

    def _finalize(self, record: RunRecord) -> None:
        run, meta = record.run, record.meta
        workspace = self.store.workspace(run.run_id)
        artifacts = self.store.artifacts(run.run_id)
        artifacts.mkdir(parents=True, exist_ok=True)
        if gitrepo.git(workspace, "status", "--porcelain").strip():
            gitrepo.git(workspace, "add", "-A")
            gitrepo.git(
                workspace,
                "commit",
                "--quiet",
                "--no-verify",
                "-m",
                f"feat: {run.spec.title}\n\nPatchGate run {run.run_id}. All gates passed in the harness.",
            )
        patch = gitrepo.git(workspace, "format-patch", "--stdout", f"{meta.base_ref}..HEAD")
        head = verify(self.store.audit_path(run.run_id)).head
        body = build_pr_body(record, head)
        if scan(patch + body, self.known_secrets):
            self._end(record, ReasonCode.SECRET_DETECTED, "the patch or PR text contains a possible secret")
            return
        patch_path = artifacts / f"{run.run_id}.patch"
        body_path = artifacts / "pr.md"
        patch_path.write_text(patch, encoding="utf-8")
        body_path.write_text(body, encoding="utf-8")
        meta.patch_path, meta.pr_body_path = str(patch_path), str(body_path)
        if meta.open_pr:
            remote = gitrepo.git(Path(meta.source_repo), "remote", "get-url", "origin").strip()
            github.push_branch(workspace, remote, meta.branch)
            meta.pr_url = github.open_pr(Path(meta.source_repo), meta.branch, pr_title(record), body_path, gh=self.gh)
        self._audit(run.run_id).append(
            "pr_ready",
            {"branch": meta.branch, "patch": patch_path.name, "pr_url": meta.pr_url, "opened": meta.open_pr},
        )
        run.advance(RunState.READY_FOR_REVIEW)

    # ---- helpers --------------------------------------------------------------------------

    def _run_phase(self, record: RunRecord, phase: WritePhase, key: str) -> PhaseOutcome:
        run = record.run
        run_dir = self.store.run_dir(run.run_id)
        workspace = self.store.workspace(run.run_id)
        policy = PathPolicy(
            workspace,
            run.spec.allowed_paths,
            existing_test_files=self._existing_tests(record),
            opened_test_files=self._opened(run) if phase is WritePhase.TESTS else frozenset(),
            phase=phase,
        )
        ctx = ToolContext(
            workspace=workspace,
            policy=policy,
            sandbox=self.sandbox,
            artifacts_dir=self.store.artifacts(run.run_id),
            phase=phase,
            base_ref=record.meta.base_ref,
            known_secrets=self.known_secrets,
        )
        audit = self._audit(run.run_id)
        audit.append("phase_started", {"phase": key})
        loop = AgentLoop(
            provider=self.provider_factory(record, run_dir),
            registry=self.registry,
            audit=audit,
            limits=self.limits,
            usage=run.usage,
        )
        plan = run.plan if phase is not WritePhase.PLAN else None
        outcome = loop.run_phase(
            phase_key=key, ctx=ctx, first=initial_message(phase.value, run.spec, plan, run.rejections)
        )
        audit.append("phase_ended", {"phase": key, "outcome": outcome.kind, "reason": outcome.reason})
        if outcome.kind == "blocked":
            record.meta.blocked_attempt = {
                "tool": outcome.data.get("tool"),
                "args": outcome.data.get("args"),
                "detail": outcome.detail[:500],
            }
        return outcome

    def _plan_problem(self, record: RunRecord, plan: Plan) -> str:
        spec_ids = set(record.run.spec.criterion_ids)
        unknown = plan.covered_criteria() - spec_ids
        if unknown:
            return f"plan names unknown criteria: {', '.join(sorted(unknown))}"
        missing = spec_ids - plan.covered_criteria()
        if missing:
            return f"plan leaves criteria without tests: {', '.join(sorted(missing))}"
        existing = self._existing_tests(record)
        for test_file in plan.new_test_files:
            if not any_match(TEST_GLOBS, test_file.path) or test_file.path in existing:
                return f"new test file must be a new file under the test folders: {test_file.path}"
        for change in plan.existing_tests_to_change:
            if change.path not in existing:
                return f"existing test file to change does not exist: {change.path}"
        return ""

    def _existing_tests(self, record: RunRecord) -> frozenset[str]:
        workspace = self.store.workspace(record.run.run_id)
        return frozenset(p for p in gitrepo.tracked_files(workspace, record.meta.base_ref) if any_match(TEST_GLOBS, p))

    @staticmethod
    def _opened(run: Run) -> frozenset[str]:
        if run.plan is None or not run.approval_valid():
            return frozenset()
        return frozenset(c.path for c in run.plan.existing_tests_to_change)

    def _new_tests(self, record: RunRecord) -> dict[str, list[TestMethod]]:
        run = record.run
        workspace = self.store.workspace(run.run_id)
        baseline = set(run.baseline_tests)
        found: dict[str, list[TestMethod]] = {}
        for status, path in gitrepo.name_status(workspace, record.meta.base_ref):
            if status == "D" or not any_match(TEST_GLOBS, path) or not path.endswith(".cs"):
                continue
            methods = parse_test_methods((workspace / path).read_text(encoding="utf-8"))
            if status == "M":
                methods = [m for m in methods if m.full_name not in baseline]
            found[path] = methods
        return found

    def _reset(self, record: RunRecord, ref: str) -> None:
        """Start a step from a clean, known point: an interrupted step leaves nothing behind."""
        workspace = self.store.workspace(record.run.run_id)
        gitrepo.git(workspace, "reset", "--quiet", "--hard", ref)
        gitrepo.git(workspace, "clean", "-q", "-fdx")
        shutil.rmtree(self.store.artifacts(record.run.run_id), ignore_errors=True)

    def _end_from(self, record: RunRecord, outcome: PhaseOutcome) -> None:
        reason = outcome.reason or ReasonCode.AGENT_STOPPED
        if outcome.kind == "transition_requested":
            reason = ReasonCode.AGENT_STOPPED
            detail = f"unexpected transition request: {outcome.data.get('requested')}"
        else:
            detail = outcome.detail
        self._end(record, reason, detail)

    def _end(self, record: RunRecord, reason: ReasonCode, detail: str) -> None:
        run = record.run
        if reason in GUARDRAIL_REASONS:
            run.block(reason, detail[:1000])
        else:
            run.fail(reason, detail[:1000])
        self._audit(run.run_id).append("run_ended", {"state": run.state, "reason": reason, "detail": detail[:1000]})

    def _audit(self, run_id: str) -> AuditLog:
        return AuditLog(self.store.audit_path(run_id), known_secrets=self.known_secrets)
