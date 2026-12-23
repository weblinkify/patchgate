"""Shared test helpers: a source repo builder, TRX writer and a fake sandbox that replays evidence."""

from __future__ import annotations

import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from xml.sax.saxutils import escape

from patchgate.sandbox.runner import SandboxResult

ROOT = Path(__file__).resolve().parents[1]


def git(cwd: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", *args],
        cwd=cwd,
        check=True,
        capture_output=True,
        text=True,
    ).stdout


def build_source_repo(tmp: Path) -> Path:
    repo = tmp / "repo"
    repo.mkdir()
    shutil.copytree(ROOT / "target", repo / "target", ignore=shutil.ignore_patterns("bin", "obj", "TestResults"))
    shutil.copytree(ROOT / "specs", repo / "specs")
    (repo / ".github/workflows").mkdir(parents=True)
    shutil.copy(ROOT / ".github/workflows/ci.yml", repo / ".github/workflows/ci.yml")
    shutil.copy(ROOT / ".gitignore", repo / ".gitignore")
    git(tmp, "init", "-q", "-b", "main", str(repo))
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "base")
    return repo


def trx(results: list[tuple[str, str, str]]) -> str:
    rows = []
    for name, outcome, message in results:
        error = f"<Output><ErrorInfo><Message>{escape(message)}</Message></ErrorInfo></Output>" if message else ""
        rows.append(f'<UnitTestResult testName="{escape(name)}" outcome="{outcome}">{error}</UnitTestResult>')
    return (
        '<?xml version="1.0"?><TestRun xmlns="http://microsoft.com/schemas/VisualStudio/TeamTest/2010">'
        f"<Results>{''.join(rows)}</Results></TestRun>"
    )


def cobertura(rate: float) -> str:
    covered = int(rate * 100)
    lines = "".join(f'<line number="{i}" hits="{1 if i <= covered else 0}"/>' for i in range(1, 101))
    return f'<?xml version="1.0"?><coverage><packages><package><classes><class filename="X.cs"><lines>{lines}</lines></class></classes></package></packages></coverage>'


@dataclass
class Evidence:
    exit_code: int
    results: list[tuple[str, str, str]] = field(default_factory=list)
    stdout: str = ""
    coverage: float | None = None


class QueueSandbox:
    """Replays one Evidence per sandbox call, in order. Records the argv of each call."""

    def __init__(self, queue: list[Evidence]) -> None:
        self.queue = list(queue)
        self.calls: list[list[str]] = []

    def run(self, workspace: Path, argv: list[str], output_dir: Path | None = None) -> SandboxResult:
        self.calls.append(argv)
        item = self.queue.pop(0)
        if output_dir is not None and item.results:
            output_dir.mkdir(parents=True, exist_ok=True)
            (output_dir / "results.trx").write_text(trx(item.results))
            if item.coverage is not None:
                (output_dir / "c1").mkdir()
                (output_dir / "c1" / "host_2026-12-23.cobertura.xml").write_text(cobertura(item.coverage))
        return SandboxResult(
            exit_code=item.exit_code,
            stdout=item.stdout,
            stderr="",
            timed_out=False,
            seconds=0.1,
            output_dir=str(output_dir) if output_dir else None,
        )
