"""Run state on disk, so an interrupted run can resume. Writes are atomic (temp file + rename)."""

from __future__ import annotations

import re
from datetime import UTC, datetime
from pathlib import Path

from pydantic import BaseModel, Field

from patchgate.domain.run import Run
from patchgate.gates.checks import GateResult

RUN_ID = re.compile(r"^[a-z0-9][a-z0-9-]{2,63}$")


class RunMeta(BaseModel):
    source_repo: str
    provider: str
    model: str
    fixture: str | None = None
    base_ref: str = ""
    tests_commit: str | None = None
    branch: str = ""
    plan_attempt: int = 0
    open_pr: bool = False
    fail_first: str = ""
    gate_results: list[GateResult] = Field(default_factory=list)
    criteria_rows: dict[str, list[str]] = Field(default_factory=dict)
    new_test_files: list[str] = Field(default_factory=list)
    pr_url: str | None = None
    pr_body_path: str | None = None
    patch_path: str | None = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    blocked_attempt: dict[str, object] = Field(default_factory=dict)


class RunRecord(BaseModel):
    run: Run
    meta: RunMeta


class RunStore:
    def __init__(self, root: Path) -> None:
        self.root = root.resolve()  # git runs in other folders; relative paths would break

    def run_dir(self, run_id: str) -> Path:
        if not RUN_ID.match(run_id):
            raise ValueError(f"invalid run id: {run_id!r}")
        return self.root / run_id

    def workspace(self, run_id: str) -> Path:
        return self.run_dir(run_id) / "workspace"

    def artifacts(self, run_id: str) -> Path:
        return self.run_dir(run_id) / "artifacts"

    def audit_path(self, run_id: str) -> Path:
        return self.run_dir(run_id) / "audit.jsonl"

    def exists(self, run_id: str) -> bool:
        return (self.run_dir(run_id) / "run.json").is_file()

    def save(self, record: RunRecord) -> None:
        path = self.run_dir(record.run.run_id) / "run.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".json.tmp")
        tmp.write_text(record.model_dump_json(indent=2), encoding="utf-8")
        tmp.replace(path)

    def load(self, run_id: str) -> RunRecord:
        path = self.run_dir(run_id) / "run.json"
        if not path.is_file():
            raise FileNotFoundError(f"no run {run_id} in {self.root}")
        return RunRecord.model_validate_json(path.read_text(encoding="utf-8"))
