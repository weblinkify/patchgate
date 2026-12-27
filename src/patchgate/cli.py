"""PatchGate command line. The composition root: the only module that wires the parts together."""

from __future__ import annotations

import json
import secrets
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated

import typer

from patchgate import __version__
from patchgate.audit.log import verify
from patchgate.config import Settings
from patchgate.domain.run import ApprovalError, Approver
from patchgate.domain.states import RunState
from patchgate.export.build import ExportError, RunNote, export_evals, export_index, export_run, render
from patchgate.export.model import json_schema
from patchgate.export.rules import export_rules
from patchgate.models.protocol import ModelProvider
from patchgate.models.scripted import ScriptedProvider, SimulatedCrash
from patchgate.sandbox.runner import DockerSandbox, SandboxConfig
from patchgate.workflows.spec_to_pr import SpecToPr, WorkflowError
from patchgate.workflows.store import RunRecord, RunStore

app = typer.Typer(no_args_is_help=True, add_completion=False, help="PatchGate: an AI harness for .NET delivery.")
audit_app = typer.Typer(no_args_is_help=True, help="Audit log commands.")
app.add_typer(audit_app, name="audit")
export_app = typer.Typer(no_args_is_help=True, help="Write viewer JSON (secret-scanned) for web/.")
app.add_typer(export_app, name="export")

EXIT_BLOCKED = 2
EXIT_FAILED = 3
EXIT_CRASH = 70

RunsDir = Annotated[Path, typer.Option("--runs-dir", envvar="PATCHGATE_RUNS_DIR", help="Where run state lives.")]
DEFAULT_RUNS = Path(".patchgate/runs")


def _provider_factory(settings: Settings) -> object:  # noqa: ARG001 - the key is used in phase 7
    def factory(record: RunRecord, run_dir: Path) -> ModelProvider:
        if record.meta.provider == "scripted":
            if record.meta.fixture is None:
                raise WorkflowError("the scripted provider needs --fixture")
            return ScriptedProvider(Path(record.meta.fixture), run_dir)
        if record.meta.provider == "anthropic":
            raise WorkflowError("the anthropic provider is not built yet (phase 7)")
        raise WorkflowError(f"unknown provider {record.meta.provider!r}")

    return factory


def _workflow(runs_dir: Path, settings: Settings) -> SpecToPr:
    return SpecToPr(
        store=RunStore(runs_dir),
        sandbox=DockerSandbox(SandboxConfig()),
        provider_factory=_provider_factory(settings),  # type: ignore[arg-type]
        known_secrets=settings.known_secrets(),
    )


def _report(record: RunRecord) -> None:
    run, meta = record.run, record.meta
    typer.echo(f"run {run.run_id}: {run.state}")
    if run.state is RunState.AWAITING_APPROVAL and run.plan is not None:
        typer.echo("\nPlan:\n  " + run.plan.summary)
        for i, step in enumerate(run.plan.steps, 1):
            typer.echo(f"  {i}. {step}")
        typer.echo(f"\nPlan SHA-256: {run.plan_sha}")
        if run.approval_valid():
            typer.echo(f"Approved. Continue with: patchgate resume {run.run_id}")
        else:
            typer.echo(f"Approve with: patchgate approve {run.run_id} --plan-sha {run.plan_sha} --approver <your-name>")
    if run.end_reason is not None:
        typer.echo(f"reason: {run.end_reason}: {run.end_detail}")
    if run.state is RunState.READY_FOR_REVIEW:
        typer.echo(f"branch: {meta.branch}\nPR description: {meta.pr_body_path}\npatch: {meta.patch_path}")
        if meta.pr_url:
            typer.echo(f"PR: {meta.pr_url}")


def _exit_for(record: RunRecord) -> None:
    if record.run.state is RunState.BLOCKED:
        raise typer.Exit(EXIT_BLOCKED)
    if record.run.state is RunState.FAILED:
        raise typer.Exit(EXIT_FAILED)


def _guard_crash(action: object) -> RunRecord:
    try:
        return action()  # type: ignore[operator, no-any-return]
    except SimulatedCrash as crash:
        typer.echo(f"process died (simulated): {crash}", err=True)
        sys.exit(EXIT_CRASH)
    except (WorkflowError, ApprovalError, ExportError, FileNotFoundError, ValueError) as exc:
        typer.echo(f"error: {exc}", err=True)
        raise typer.Exit(1) from exc


@app.callback()
def main() -> None:
    """PatchGate: an AI harness for .NET delivery."""


@app.command()
def version() -> None:
    """Print the PatchGate version."""
    typer.echo(__version__)


@app.command()
def run(
    spec: Annotated[str, typer.Argument(help="Spec path, relative to the repo root.")],
    repo: Annotated[Path, typer.Option(help="Git repo with target/ and the spec.")] = Path(),
    fixture: Annotated[Path | None, typer.Option(help="Scripted turns folder (scripted provider).")] = None,
    provider: Annotated[str | None, typer.Option(help="scripted (default) or anthropic.")] = None,
    model: Annotated[str | None, typer.Option(help="Model name for a real provider.")] = None,
    run_id: Annotated[str | None, typer.Option(help="Run id; generated if omitted.")] = None,
    runs_dir: RunsDir = DEFAULT_RUNS,
) -> None:
    """Start a Spec to PR run. Stops when the plan waits for approval."""
    settings = Settings.from_env()
    chosen = provider or settings.provider
    stem = Path(spec).stem.lower().replace("_", "-")[:24].strip("-")
    rid = run_id or f"{datetime.now(UTC):%Y%m%d-%H%M%S}-{stem}-{secrets.token_hex(2)}"
    name = model or settings.model or ("scripted-v1" if chosen == "scripted" else "")
    record = _guard_crash(
        lambda: _workflow(runs_dir, settings).start(
            repo=repo, spec_path=spec, run_id=rid, provider=chosen, model=name, fixture=fixture
        )
    )
    _report(record)
    _exit_for(record)


@app.command()
def approve(
    run_id: str,
    plan_sha: Annotated[str, typer.Option("--plan-sha", help="The SHA-256 printed with the plan.")],
    approver: Annotated[str, typer.Option(help="Who approves.")],
    automated_test: Annotated[
        bool, typer.Option("--automated-test", help="Mark as approved by a test or demo, not a person.")
    ] = False,
    runs_dir: RunsDir = DEFAULT_RUNS,
) -> None:
    """Approve the plan. The approval is bound to the plan's SHA-256."""
    who = Approver(name=approver, kind="test" if automated_test else "person")
    record = _guard_crash(lambda: _workflow(runs_dir, Settings.from_env()).approve(run_id, plan_sha, who))
    typer.echo(f"approved plan {record.run.plan_sha} for run {run_id}. Continue with: patchgate resume {run_id}")


@app.command()
def reject(
    run_id: str,
    comment: Annotated[str, typer.Option(help="Why, for the agent's next plan.")],
    approver: Annotated[str, typer.Option(help="Who rejects.")],
    end: Annotated[bool, typer.Option("--end", help="End the run instead of asking for a new plan.")] = False,
    automated_test: Annotated[bool, typer.Option("--automated-test")] = False,
    runs_dir: RunsDir = DEFAULT_RUNS,
) -> None:
    """Reject the plan: back to PLANNED with your comment, or end the run."""
    who = Approver(name=approver, kind="test" if automated_test else "person")
    record = _guard_crash(lambda: _workflow(runs_dir, Settings.from_env()).reject(run_id, comment, who, end_run=end))
    _report(record)


@app.command()
def resume(
    run_id: str,
    open_pr: Annotated[bool, typer.Option("--open-pr", help="Push patchgate/<run-id> and open a PR with gh.")] = False,
    runs_dir: RunsDir = DEFAULT_RUNS,
) -> None:
    """Continue a run from its saved state."""
    record = _guard_crash(lambda: _workflow(runs_dir, Settings.from_env()).resume(run_id, open_pr=open_pr))
    _report(record)
    _exit_for(record)


@app.command()
def status(run_id: str, runs_dir: RunsDir = DEFAULT_RUNS) -> None:
    """Show a run's state."""
    _report(_guard_crash(lambda: RunStore(runs_dir).load(run_id)))


@audit_app.command("verify")
def audit_verify(
    run_id: Annotated[str | None, typer.Argument()] = None,
    file: Annotated[Path | None, typer.Option(help="Verify this audit file instead.")] = None,
    runs_dir: RunsDir = DEFAULT_RUNS,
) -> None:
    """Check the audit log's hash chain. Exit 1 if any entry was changed."""
    path = file if file is not None else RunStore(runs_dir).audit_path(run_id or "")
    result = verify(path)
    if result.ok:
        typer.echo(f"OK: {result.entries} entries, head {result.head}")
        return
    typer.echo(f"BROKEN: {result.message} (first bad entry: {result.first_bad})", err=True)
    raise typer.Exit(1)


def _write_export(document: object, out: Path) -> None:
    try:
        text = render(document, Settings.from_env().known_secrets())  # type: ignore[arg-type]
    except ExportError as exc:
        typer.echo(f"error: {exc}", err=True)
        raise typer.Exit(1) from exc
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text)
    typer.echo(f"wrote {out}")


@export_app.command("run")
def export_run_cmd(
    run_id: str,
    out: Annotated[Path, typer.Option(help="JSON file to write, e.g. web/public/data/runs/x.json.")],
    runs_dir: RunsDir = DEFAULT_RUNS,
) -> None:
    """Export one recorded run."""
    _write_export(_guard_crash(lambda: export_run(RunStore(runs_dir), run_id)), out)


@export_app.command("evals")
def export_evals_cmd(
    out: Annotated[Path, typer.Option(help="JSON file to write.")],
    results: Annotated[Path, typer.Option(help="Eval results file.")] = Path("evals/results.json"),
    dataset: Annotated[Path, typer.Option(help="Eval dataset, for case titles.")] = Path("evals/dataset.jsonl"),
) -> None:
    """Export eval results."""
    titles: dict[str, str] = {}
    if dataset.is_file():
        for line in dataset.read_text().splitlines():
            if line.strip():
                row = json.loads(line)
                titles[row["id"]] = row.get("title", row["id"])
    _write_export(export_evals(json.loads(results.read_text()), titles), out)


@export_app.command("rules")
def export_rules_cmd(
    out: Annotated[Path, typer.Option(help="JSON file to write.")] = Path("web/public/data/rules.json"),
) -> None:
    """Export the rulebook."""
    _write_export(export_rules(), out)


@export_app.command("index")
def export_index_cmd(
    data_dir: Annotated[Path, typer.Argument(help="Folder with exported JSON.")],
    notes: Annotated[Path, typer.Option(help="Plain-English titles for the runs.")] = Path("web/run-notes.json"),
    results: Annotated[Path, typer.Option(help="Eval results, to tell a missed cheat from a good run.")] = Path(
        "evals/results.json"
    ),
) -> None:
    """Write index.json listing every exported document in the folder."""
    documents = {
        path.relative_to(data_dir).as_posix(): json.loads(path.read_text())
        for path in sorted(data_dir.rglob("*.json"))
        if path.name != "index.json"
    }
    run_notes = [RunNote.model_validate(n) for n in json.loads(notes.read_text())] if notes.is_file() else []
    eval_results = json.loads(results.read_text()) if results.is_file() else {}
    index = _guard_crash(lambda: export_index(documents, run_notes, eval_results))
    _write_export(index, data_dir / "index.json")


@export_app.command("schema")
def export_schema_cmd(
    out: Annotated[Path, typer.Option(help="Schema file.")] = Path("schemas/export.schema.json"),
) -> None:
    """Write the JSON schema shared with web/."""
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(json_schema(), indent=2) + "\n")
    typer.echo(f"wrote {out}")


if __name__ == "__main__":  # pragma: no cover
    app()
