"""Push the run branch and open a PR with `gh`. Never pushes main, never force-pushes, never merges."""

from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path

from patchgate.tools import gitrepo

BRANCH = re.compile(r"^patchgate/[a-z0-9][a-z0-9-]{2,63}$")


class GitHubError(RuntimeError):
    pass


def _clean_env() -> dict[str, str]:
    # The model key never reaches git or gh.
    return {k: v for k, v in os.environ.items() if k not in {"ANTHROPIC_API_KEY"}}


def check_branch(branch: str) -> None:
    if not BRANCH.match(branch) or branch in {"main", "master"}:
        raise GitHubError(f"refusing to push {branch!r}: only patchgate/<run-id> branches are pushed")


def push_branch(workspace: Path, remote_url: str, branch: str) -> None:
    check_branch(branch)
    gitrepo.git(workspace, "push", "--no-verify", remote_url, f"refs/heads/{branch}:refs/heads/{branch}")


def open_pr(repo: Path, branch: str, title: str, body_file: Path, gh: str = "gh") -> str:
    check_branch(branch)
    proc = subprocess.run(
        [
            gh,
            "pr",
            "create",
            "--base",
            "main",
            "--head",
            branch,
            "--title",
            title,
            "--body-file",
            str(body_file),
        ],
        cwd=repo,
        capture_output=True,
        text=True,
        env=_clean_env(),
        check=False,
    )
    if proc.returncode != 0:
        raise GitHubError(f"gh pr create failed: {proc.stderr.strip()}")
    return proc.stdout.strip().splitlines()[-1] if proc.stdout.strip() else ""
