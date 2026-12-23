"""One harness-run `dotnet test` in the sandbox, turned into evidence the gates can judge."""

from __future__ import annotations

import shutil
import uuid
from pathlib import Path

from pydantic import BaseModel

from patchgate.domain.criteria import TestOutcome
from patchgate.dotnet.build_errors import BuildError, parse_build_errors
from patchgate.dotnet.coverage import line_rate, merge_cobertura
from patchgate.dotnet.safe_xml import UnsafeXmlError
from patchgate.dotnet.trx import TrxResult, parse_trx_files
from patchgate.policy.commands import build_command
from patchgate.sandbox.runner import Sandbox


class TestRunEvidence(BaseModel):
    __test__ = False

    exit_code: int
    timed_out: bool
    results: dict[str, TrxResult]
    build_errors: list[BuildError]
    coverage: float | None = None
    output_tail: str = ""

    def outcomes(self) -> dict[str, TestOutcome]:
        return {name: r.outcome for name, r in self.results.items()}

    def cases(self, method: str) -> list[TrxResult]:
        """All results for one test method: the method itself or its theory cases."""
        return [r for name, r in self.results.items() if name == method or name.startswith(method + "(")]


def collect_evidence(sandbox: Sandbox, workspace: Path, artifacts_dir: Path, *, coverage: bool) -> TestRunEvidence:
    out_dir = artifacts_dir / f"evidence-{uuid.uuid4().hex[:8]}"
    argv = build_command("dotnet_test", {"coverage": True} if coverage else {})
    result = sandbox.run(workspace, argv, out_dir)
    try:
        results = parse_trx_files(out_dir)
        rate: float | None = None
        if coverage:
            reports = sorted(out_dir.rglob("coverage.cobertura.xml"))
            rate = line_rate(merge_cobertura(reports)) if reports else None
    except UnsafeXmlError:
        results, rate = {}, None
    finally:
        shutil.rmtree(out_dir, ignore_errors=True)
    return TestRunEvidence(
        exit_code=result.exit_code,
        timed_out=result.timed_out,
        results=results,
        build_errors=parse_build_errors(result.stdout),
        coverage=rate,
        output_tail=(result.stdout + "\n" + result.stderr)[-4000:],
    )
