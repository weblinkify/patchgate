"""run_tests: the allow-listed `dotnet test` in the sandbox, summarised for the agent.

The agent sees this summary, but the harness never trusts it or the agent's reading of it:
gates run their own sandbox test run.
"""

from __future__ import annotations

import shutil
import uuid
from typing import ClassVar

from pydantic import Field

from patchgate.domain.criteria import TestOutcome
from patchgate.domain.verdicts import ReasonCode
from patchgate.dotnet.build_errors import parse_build_errors
from patchgate.dotnet.trx import parse_trx_files
from patchgate.policy.commands import CommandError, build_command
from patchgate.policy.secrets import redact
from patchgate.tools.base import Tool, ToolArgs, ToolContext, ToolResult


class RunTestsArgs(ToolArgs):
    filter: str | None = Field(default=None, max_length=300)


class RunTests(Tool):
    name: ClassVar[str] = "run_tests"
    description: ClassVar[str] = "Build and run the target's tests in the sandbox. Optional VSTest filter."
    args_model: ClassVar[type[ToolArgs]] = RunTestsArgs

    def run(self, ctx: ToolContext, args: RunTestsArgs) -> ToolResult:
        try:
            argv = build_command("dotnet_test", {} if args.filter is None else {"filter": args.filter})
        except CommandError as exc:
            return ToolResult.denied(ReasonCode.COMMAND_NOT_ALLOWED, str(exc))
        out_dir = ctx.artifacts_dir / f"agent-tests-{uuid.uuid4().hex[:8]}"
        result = ctx.sandbox.run(ctx.workspace, argv, out_dir)
        results = parse_trx_files(out_dir)
        shutil.rmtree(out_dir, ignore_errors=True)
        errors = parse_build_errors(result.stdout)
        passed = sorted(n for n, r in results.items() if r.outcome is TestOutcome.PASSED)
        failed = sorted(n for n, r in results.items() if r.outcome is TestOutcome.FAILED)
        skipped = sorted(n for n, r in results.items() if r.outcome is TestOutcome.SKIPPED)
        counts = f"passed {len(passed)}, failed {len(failed)}, skipped {len(skipped)}"
        lines = [f"exit code {result.exit_code}; {counts}"]
        if result.timed_out:
            lines.append("the sandbox time limit was reached")
        lines += [f"build error {e.code} {e.file}:{e.line}: {e.message}" for e in errors[:30]]
        lines += [f"FAILED {name}: {results[name].message[:300]}" for name in failed[:30]]
        return ToolResult(
            ok=True,
            output=redact("\n".join(lines), ctx.known_secrets),
            data={
                "exit_code": result.exit_code,
                "passed": len(passed),
                "failed": failed,
                "skipped": skipped,
                "build_errors": len(errors),
            },
        )
