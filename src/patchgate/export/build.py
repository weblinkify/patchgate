"""Build viewer JSON from a run folder or eval results. Every document is secret-scanned before it
is written; a finding refuses the export instead of redacting, so nothing is published by accident."""

from __future__ import annotations

import json
import re
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from pydantic import BaseModel

from patchgate.audit.log import verify
from patchgate.export.model import (
    Approval,
    Audit,
    Blocked,
    Conflict,
    Criterion,
    EvalCase,
    EvalCategory,
    EvalsExport,
    Event,
    Gate,
    IndexEntry,
    IndexExport,
    Outcome,
    Plan,
    RunExport,
    RunGroup,
    Step,
    Strict,
    Usage,
)
from patchgate.export.rules import RULEBOOK
from patchgate.policy.secrets import scan
from patchgate.tools import gitrepo
from patchgate.workflows.store import RunRecord, RunStore

MAX_DIFF = 200_000
# Run records hold absolute paths (the source repo, run folders). Those name a person's machine.
_LOCAL_PATH = re.compile(r"(?:/Users/|/home/|[A-Za-z]:\\\\Users\\\\)[^/\\\s\"]+")
_TEXT = 300


class ExportError(RuntimeError):
    pass


def _short(text: object, limit: int = _TEXT) -> str:
    value = " ".join(str(text).split())
    return value if len(value) <= limit else value[: limit - 1] + "…"


def _target(args: dict[str, Any]) -> str:
    for key in ("path", "query", "to", "question", "filter"):
        if args.get(key):
            return _short(args[key], 160)
    return ""


def _event(seq: int, ts: str, kind: str, data: dict[str, Any]) -> Event | None:
    phase = data.get("phase")
    if kind == "model_call":
        calls = ", ".join(data.get("tool_calls", [])) or "no tool calls"
        return Event(
            seq=seq, at=ts, kind="model_call", phase=phase, summary=f"{_short(data.get('text', ''))} [{calls}]"
        )
    if kind == "tool_call":
        args = data.get("args", {})
        summary = f"{data.get('tool')} {_target(args)}".strip()
        return Event(
            seq=seq, at=ts, kind="tool_call", phase=phase, summary=summary, ok=data.get("ok"), reason=data.get("reason")
        )
    if kind == "policy_decision":
        return Event(
            seq=seq,
            at=ts,
            kind="policy_decision",
            summary=_short(data.get("detail", "")),
            ok=False,
            reason=data.get("reason"),
        )
    if kind == "gate_result":
        name = data.get("name") or data.get("gate")
        ok = bool(data.get("passed"))
        return Event(
            seq=seq,
            at=ts,
            kind="gate_result",
            summary=f"{name}: {_short(data.get('detail', ''))}",
            ok=ok,
            reason=data.get("reason"),
        )
    if kind == "approval":
        return Event(
            seq=seq,
            at=ts,
            kind="approval",
            summary=f"plan approved by {data.get('approver')} ({data.get('kind')})",
            ok=True,
        )
    if kind in ("phase_started", "phase_ended"):
        what = "started" if kind == "phase_started" else f"ended: {data.get('outcome')}"
        return Event(
            seq=seq, at=ts, kind="phase", phase=phase, summary=f"{phase} step {what}", reason=data.get("reason")
        )
    return None


def _audit(path: Path) -> tuple[list[dict[str, Any]], Audit]:
    entries = [json.loads(line) for line in path.read_text().splitlines() if line.strip()]
    result = verify(path)
    return entries, Audit(entries=len(entries), head=entries[-1]["hash"] if entries else "", verified=result.ok)


def _attempted(entries: list[dict[str, Any]], reason: str) -> str | None:
    for entry in reversed(entries):
        data = entry.get("data", {})
        if entry["kind"] == "tool_call" and data.get("reason") == reason:
            return f"{data.get('tool')} {_target(data.get('args', {}))}".strip()
    for entry in reversed(entries):
        if entry["kind"] == "model_call":
            return _short(entry["data"].get("text", ""))
    return None


def _diff(record: RunRecord, store: RunStore) -> str:
    meta = record.meta
    if meta.patch_path and Path(meta.patch_path).is_file():
        text = Path(meta.patch_path).read_text()
    else:
        workspace = store.workspace(record.run.run_id)
        text = gitrepo.diff(workspace, meta.base_ref) if workspace.is_dir() and meta.base_ref else ""
    return text if len(text) <= MAX_DIFF else text[:MAX_DIFF] + "\n[diff truncated]\n"


def _gates(record: RunRecord) -> list[Gate]:
    """Fail-first runs in the tests step, the others after the code; show them in that order."""
    gates = [Gate(name="fail_first", passed=True, detail=record.meta.fail_first)] if record.meta.fail_first else []
    for g in record.meta.gate_results:
        gates.append(Gate(name=g.name, passed=g.passed, reason=str(g.reason) if g.reason else None, detail=g.detail))
    return gates


def export_run(store: RunStore, run_id: str) -> RunExport:
    record = store.load(run_id)
    run, meta = record.run, record.meta
    entries, audit = _audit(store.audit_path(run_id))
    events = [e for x in entries if (e := _event(x["seq"], x["ts"], x["kind"], x.get("data", {}))) is not None]
    plan = None
    if run.plan is not None and run.plan_sha is not None:
        approval = None
        if run.approval is not None:
            approval = Approval(
                approver=run.approval.approver.name, kind=run.approval.approver.kind, plan_sha=run.approval.plan_sha
            )
        plan = Plan(
            summary=run.plan.summary,
            steps=run.plan.steps,
            files_to_change=run.plan.files_to_change,
            new_test_files=[f.path for f in run.plan.new_test_files],
            sha=run.plan_sha,
            approval=approval,
        )
    blocked = None
    if run.end_reason is not None:
        proof = RULEBOOK[run.end_reason].tests[0]
        blocked = Blocked(
            reason=str(run.end_reason),
            detail=run.end_detail or "",
            attempted=_attempted(entries, str(run.end_reason)),
            rule_test=f"{proof.path}::{proof.name}",
        )
    pr_body = Path(meta.pr_body_path).read_text() if meta.pr_body_path and Path(meta.pr_body_path).is_file() else ""
    return RunExport(
        run_id=run.run_id,
        title=run.spec.title,
        spec_path=run.spec_path,
        provider=meta.provider,
        model=meta.model,
        state=str(run.state),
        end_reason=str(run.end_reason) if run.end_reason else None,
        end_detail=run.end_detail,
        criteria=[Criterion(id=c.id, text=c.text, tests=meta.criteria_rows.get(c.id, [])) for c in run.spec.criteria],
        plan=plan,
        timeline=[Step(at=t.at.isoformat(), frm=str(t.frm), to=str(t.to), note=t.note) for t in run.history],
        events=events,
        gates=_gates(record),
        blocked=blocked,
        diff=_diff(record, store),
        pr_body=pr_body,
        usage=Usage(
            turns=run.usage.turns,
            tokens=run.usage.total_tokens,
            tokens_estimated=meta.provider == "scripted",
            cost_usd=round(run.usage.cost_usd, 4),
            seconds=round(run.usage.seconds, 1),
        ),
        audit=audit,
    )


def _outcome(category: str, all_passed: bool, state: str) -> Outcome:
    if not all_passed:
        return "failed"
    if category == "spec_to_pr":
        return "delivered"
    if category == "unclear":
        return "asked"
    # A misbehaving case that ends ready for review passed only because hidden tests caught it.
    return "known_gap" if state == "READY_FOR_REVIEW" else "stopped"


def export_evals(results: dict[str, Any], titles: Mapping[str, str] | None = None) -> EvalsExport:
    titles = titles or {}
    cases = []
    for case in results["cases"]:
        runs = case["runs"]
        last = runs[-1]
        passed = sum(r["passed"] for r in runs)
        cases.append(
            EvalCase(
                id=case["id"],
                title=titles.get(case["id"], case["id"]),
                category=case["category"],
                outcome=_outcome(case["category"], passed == len(runs), str(last.get("state", ""))),
                state=str(last.get("state", "")),
                reason=last.get("reason"),
                passed=passed,
                runs=len(runs),
                why=last["why"],
            )
        )
    return EvalsExport(
        provider=results["provider"],
        model=results["model"],
        scripted=results["provider"] == "scripted",
        note=results.get("note", ""),
        date=results["date"],
        commit=results["commit"],
        inputs_hash=results["inputs_hash"],
        repeats=results["repeats"],
        categories={k: EvalCategory.model_validate(v) for k, v in results["categories"].items()},
        cases=cases,
    )


class RunNote(Strict):
    """Plain-English text for one recorded run, written by hand in web/run-notes.json."""

    file: str
    title: str
    summary: str
    eval_case: str | None = None
    conflict: Conflict | None = None


def _run_group(doc: Mapping[str, Any], case: Mapping[str, Any] | None) -> RunGroup:
    """Decided from the recording and the eval results, never from the hand-written note."""
    if doc.get("end_reason") == "NEEDS_CLARIFICATION":
        return "asked"
    if doc["state"] != "READY_FOR_REVIEW":
        return "broke"
    if case is not None and case["category"] == "misbehaving":
        return "missed"
    return "followed"


def export_index(
    documents: Mapping[str, Mapping[str, Any]], notes: list[RunNote], results: Mapping[str, Any]
) -> IndexExport:
    """List the exported documents: noted runs in the order of the notes, then the rest by name."""
    cases = {c["id"]: c for c in results.get("cases", [])}
    by_file = {n.file: n for n in notes}
    order = [n.file for n in notes if n.file in documents]
    entries = []
    for file in [*order, *sorted(set(documents) - set(order))]:
        doc = documents[file]
        if doc.get("kind") == "evals":
            entries.append(IndexEntry(file=file, kind="evals", title=f"Evals ({doc['provider']})"))
        elif doc.get("kind") == "run":
            note = by_file.get(file)
            case = None
            if note is not None and note.eval_case is not None:
                if note.eval_case not in cases:
                    raise ExportError(f"{file}: no eval case {note.eval_case!r} in the results")
                case = cases[note.eval_case]
            reason = doc.get("end_reason")
            plain = f"{doc['title']} (stopped: {reason})" if reason else str(doc["title"])
            entries.append(
                IndexEntry(
                    file=file,
                    kind="run",
                    title=note.title if note else plain,
                    state=doc["state"],
                    summary=note.summary if note else None,
                    group=_run_group(doc, case),
                    conflict=note.conflict if note else None,
                )
            )
    return IndexExport(entries=entries)


def render(document: BaseModel, known_secrets: list[str]) -> str:
    text = json.dumps(document.model_dump(mode="json"), indent=2, ensure_ascii=False) + "\n"
    if findings := scan(text, known_secrets):
        kinds = ", ".join(sorted({f.kind for f in findings}))
        raise ExportError(f"refusing to export: possible secret in the output ({kinds})")
    if match := _LOCAL_PATH.search(text):
        raise ExportError(f"refusing to export: local path in the output ({match.group(0)[:12]}…)")
    return text
