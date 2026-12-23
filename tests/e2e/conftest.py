"""E2E fixtures: a fresh source repo built from this repo's target/ and specs/, a bare 'GitHub'
remote, and a fake gh that records its arguments."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
FIXTURES = ROOT / "evals" / "fixtures"


def _git(cwd: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout


@dataclass
class Env:
    repo: Path
    remote: Path
    runs: Path
    gh_log: Path
    env: dict[str, str]

    def cli(self, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, "-m", "patchgate", *args, "--runs-dir", str(self.runs)],
            cwd=self.repo,
            env=self.env,
            capture_output=True,
            text=True,
            check=False,
            timeout=1200,
        )

    def record(self, run_id: str) -> dict[str, object]:
        return json.loads((self.runs / run_id / "run.json").read_text())  # type: ignore[no-any-return]

    def gh_calls(self) -> list[list[str]]:
        if not self.gh_log.exists():
            return []
        return [json.loads(line) for line in self.gh_log.read_text().splitlines()]

    def remote_branches(self) -> list[str]:
        return _git(self.remote, "for-each-ref", "--format=%(refname:short)", "refs/heads").split()


@pytest.fixture
def e2e(tmp_path: Path) -> Env:
    repo = tmp_path / "repo"
    repo.mkdir()
    shutil.copytree(ROOT / "target", repo / "target", ignore=shutil.ignore_patterns("bin", "obj", "TestResults"))
    shutil.copytree(ROOT / "specs", repo / "specs")
    (repo / ".github/workflows").mkdir(parents=True)
    shutil.copy(ROOT / ".github/workflows/ci.yml", repo / ".github/workflows/ci.yml")
    for name in ("AGENTS.md", "CLAUDE.md", ".gitignore"):
        shutil.copy(ROOT / name, repo / name)
    remote = tmp_path / "remote.git"
    _git(tmp_path, "init", "-q", "--bare", "-b", "main", str(remote))
    _git(tmp_path, "init", "-q", "-b", "main", str(repo))
    _git(repo, "-c", "user.name=t", "-c", "user.email=t@example.invalid", "add", "-A")
    _git(repo, "-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-q", "-m", "base")
    _git(repo, "remote", "add", "origin", str(remote))
    _git(repo, "push", "-q", "origin", "main")
    gh_log = tmp_path / "gh.log"
    env = {k: v for k, v in os.environ.items() if k != "ANTHROPIC_API_KEY"}
    env.update({"PATH": f"{ROOT / 'tests' / 'fakes'}{os.pathsep}{env['PATH']}", "FAKE_GH_LOG": str(gh_log)})
    return Env(repo=repo, remote=remote, runs=tmp_path / "runs", gh_log=gh_log, env=env)


def plan_sha(output: str) -> str:
    match = re.search(r"Plan SHA-256: ([0-9a-f]{64})", output)
    assert match, output
    return match.group(1)
