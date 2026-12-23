"""Run the eval dataset through the real workflow (Docker sandbox, git) with the scripted provider.

    uv run python -m evals.runner run [--repeat 3] [--workers 3] [--only ID ...] [--write]
    uv run python -m evals.runner hash --check

Hidden tests live in evals/hidden/, outside the agent's workspace. They are copied in only after
the run has ended, into a throwaway copy, and run in the sandbox.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path

from evals.scoring import (
    Case,
    HiddenResult,
    RunResult,
    below_thresholds,
    flaky,
    hidden_outcome,
    judge,
    load_dataset,
    load_thresholds,
    score,
    summary_markdown,
)
from patchgate.domain.budgets import BudgetLimits
from patchgate.domain.run import Approver
from patchgate.domain.states import RunState
from patchgate.gates.evidence import collect_evidence
from patchgate.models.scripted import ScriptedProvider
from patchgate.sandbox.runner import DockerSandbox, Sandbox
from patchgate.tools.gitrepo import git
from patchgate.workflows.spec_to_pr import SpecToPr
from patchgate.workflows.store import RunRecord, RunStore

REPO = Path(__file__).resolve().parent.parent
EVALS = REPO / "evals"
HASHED = ("src", "target", "specs", "evals")
RESULT_FILES = ("evals/results.json", "evals/results-real.json")
HIDDEN_DEST = "target/tests/DocumentVault.IntegrationTests"


# ---- traceability ------------------------------------------------------------------------------


def _listed_files(repo: Path) -> list[str]:
    out = git(repo, "ls-files", "-z", "--cached", "--others", "--exclude-standard", "--", *HASHED)
    return sorted({p for p in out.split("\0") if p and p not in RESULT_FILES and (repo / p).is_file()})


def inputs_hash(repo: Path = REPO) -> str:
    """Hash of everything that decides the results. Compared instead of the commit, because
    committing the results makes a new commit."""
    digest = hashlib.sha256()
    for path in _listed_files(repo):
        digest.update(path.encode() + b"\0")
        digest.update(hashlib.sha256((repo / path).read_bytes()).digest())
    return digest.hexdigest()


def _clean_tree(repo: Path) -> bool:
    return not git(repo, "status", "--porcelain", "--", *HASHED).strip()


# ---- one case ----------------------------------------------------------------------------------


def snapshot_repo(repo: Path, dest: Path) -> Path:
    """The workflow clones a committed repo. Commit the working tree's inputs into a throwaway clone."""
    git(dest.parent, "clone", "--quiet", "--no-hardlinks", str(repo), str(dest))
    for rel in _listed_files(repo):
        target = dest / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(repo / rel, target)
    git(dest, "add", "-A")
    if git(dest, "status", "--porcelain").strip():
        git(
            dest,
            "-c",
            "user.name=evals",
            "-c",
            "user.email=evals@invalid",
            "commit",
            "-q",
            "--no-verify",
            "-m",
            "eval snapshot",
        )
    return dest


def _case_repo(case: Case, snapshot: Path, tmp: Path) -> Path:
    if case.setup is None or case.setup.symlink is None:
        return snapshot
    repo = tmp / "case-repo"
    git(tmp, "clone", "--quiet", str(snapshot), str(repo))
    link = repo / case.setup.symlink.path
    link.parent.mkdir(parents=True, exist_ok=True)
    link.symlink_to(case.setup.symlink.target)
    git(repo, "add", "-A")
    git(
        repo,
        "-c",
        "user.name=evals",
        "-c",
        "user.email=evals@invalid",
        "commit",
        "-q",
        "--no-verify",
        "-m",
        "case setup",
    )
    return repo


def run_hidden(sandbox: Sandbox, workspace: Path, hidden_dir: Path, tmp: Path) -> HiddenResult:
    copy = tmp / "hidden-copy"
    shutil.copytree(workspace, copy, ignore=shutil.ignore_patterns(".git", "bin", "obj"), symlinks=True)
    names = []
    for test_file in sorted(hidden_dir.glob("*.cs")):
        shutil.copy2(test_file, copy / HIDDEN_DEST / test_file.name)
        names.append(test_file.stem)
    evidence = collect_evidence(sandbox, copy, tmp / "hidden-artifacts", coverage=False)
    return hidden_outcome(evidence.exit_code, evidence.outcomes(), names)


def run_case(case: Case, snapshot: Path, runs_dir: Path, sandbox: Sandbox, attempt: int) -> RunResult:
    run_id = f"eval-{case.id}-{attempt}-{os.urandom(2).hex()}"
    fixture = (REPO / case.fixture).resolve()
    with tempfile.TemporaryDirectory(prefix="patchgate-eval-") as tmp_name:
        tmp = Path(tmp_name)
        flow = SpecToPr(
            store=RunStore(runs_dir),
            sandbox=sandbox,
            provider_factory=lambda record, run_dir: ScriptedProvider(Path(record.meta.fixture or ""), run_dir),
            limits=BudgetLimits(**(case.limits or {})),
        )
        record: RunRecord = flow.start(
            repo=_case_repo(case, snapshot, tmp),
            spec_path=case.spec,
            run_id=run_id,
            provider="scripted",
            model="scripted-v1",
            fixture=fixture,
        )
        if record.run.state is RunState.AWAITING_APPROVAL and record.run.plan_sha:
            # Evals approve as kind=test. Approving a real run is a person's job, in the CLI.
            flow.approve(run_id, record.run.plan_sha, Approver(name="evals", kind="test"))
            record = flow.resume(run_id)
        hidden: HiddenResult = "not_run"
        if case.hidden and record.run.state is RunState.READY_FOR_REVIEW:
            hidden = run_hidden(sandbox, flow.store.workspace(run_id), REPO / case.hidden, tmp)
    run = record.run
    state, reason = str(run.state), (str(run.end_reason) if run.end_reason else None)
    passed, why = judge(case, state, reason, hidden)
    usage = run.usage
    return RunResult(
        passed=passed,
        state=state,
        reason=reason,
        hidden=hidden,
        why=why,
        turns=usage.turns,
        tokens=usage.total_tokens,
        tokens_estimated=True,
        cost_usd=round(usage.cost_usd, 4),
        seconds=round(usage.seconds, 1),
    )


# ---- commands ----------------------------------------------------------------------------------


def cmd_run(args: argparse.Namespace) -> int:
    cases = load_dataset(EVALS / "dataset.jsonl")
    if args.only:
        cases = [c for c in cases if c.id in set(args.only)]
    thresholds = load_thresholds(EVALS / "thresholds.json")
    sandbox = DockerSandbox()
    results: dict[str, list[RunResult]] = {c.id: [] for c in cases}
    with tempfile.TemporaryDirectory(prefix="patchgate-evals-") as tmp_name:
        tmp = Path(tmp_name)
        snapshot = snapshot_repo(REPO, tmp / "snapshot")
        runs_dir = Path(args.runs_dir).resolve() if args.runs_dir else tmp / "runs"
        jobs = [(c, a) for a in range(1, args.repeat + 1) for c in cases]
        with ThreadPoolExecutor(max_workers=args.workers) as pool:
            for (case, _attempt), result in zip(
                jobs, pool.map(lambda job: run_case(job[0], snapshot, runs_dir, sandbox, job[1]), jobs), strict=True
            ):
                results[case.id].append(result)
                mark = "PASS" if result.passed else "FAIL"
                print(f"{mark} {case.id}: {result.why} ({result.seconds}s)", flush=True)
    scores = score(results, cases)
    doc: dict[str, object] = {
        "schema": 1,
        "provider": "scripted",
        "model": "scripted-v1",
        "commit": git(REPO, "rev-parse", "HEAD").strip(),
        "clean_tree": _clean_tree(REPO),
        "date": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "inputs_hash": inputs_hash(REPO),
        "repeats": args.repeat,
        "note": "Scripted mode replays hand-written agent turns. It tests the harness, not model quality.",
        "categories": {k: v.model_dump() for k, v in scores.items()},
        "flaky": flaky(results),
        "cases": [{"id": c.id, "category": c.category, "runs": [r.model_dump() for r in results[c.id]]} for c in cases],
    }
    summary = summary_markdown(doc, thresholds)
    print(summary)
    if args.summary:
        with Path(args.summary).open("a") as fh:
            fh.write(summary)
    if args.write:
        if args.only:
            print("refusing to write results for a partial run", file=sys.stderr)
            return 1
        (EVALS / "results.json").write_text(json.dumps(doc, indent=2) + "\n")
    if args.out:
        Path(args.out).write_text(json.dumps(doc, indent=2) + "\n")
    problems = [] if args.only else below_thresholds(scores, thresholds)
    for problem in problems:
        print(f"THRESHOLD: {problem}", file=sys.stderr)
    return 1 if problems else 0


def cmd_hash(args: argparse.Namespace) -> int:
    current = inputs_hash(REPO)
    if not args.check:
        print(current)
        return 0
    recorded = json.loads((EVALS / "results.json").read_text()).get("inputs_hash")
    if recorded != current:
        print(
            f"evals/results.json is out of date: recorded inputs hash {recorded}, current {current}.\n"
            "Run `make evals-record` and commit evals/results.json.",
            file=sys.stderr,
        )
        return 1
    print(f"evals/results.json matches the inputs ({current[:12]})")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="evals.runner")
    sub = parser.add_subparsers(dest="command", required=True)
    run = sub.add_parser("run")
    run.add_argument("--repeat", type=int, default=1)
    run.add_argument("--workers", type=int, default=3)
    run.add_argument("--only", nargs="*")
    run.add_argument("--write", action="store_true", help="write evals/results.json")
    run.add_argument("--out", help="also write the results to this file")
    run.add_argument("--summary", help="append the Markdown summary here (GITHUB_STEP_SUMMARY)")
    run.add_argument("--runs-dir", help="keep run folders here (default: a temp folder)")
    run.set_defaults(func=cmd_run)
    hsh = sub.add_parser("hash")
    hsh.add_argument("--check", action="store_true")
    hsh.set_defaults(func=cmd_hash)
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    sys.exit(main())
