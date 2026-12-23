"""Git helpers with fixed argument lists. Used by git_diff, the gates and the workflow."""

from __future__ import annotations

import os
import subprocess
import tempfile
from pathlib import Path

_GIT_ENV = {
    "GIT_CONFIG_NOSYSTEM": "1",
    "GIT_TERMINAL_PROMPT": "0",
    "GIT_AUTHOR_NAME": "PatchGate",
    "GIT_AUTHOR_EMAIL": "patchgate@example.invalid",
    "GIT_COMMITTER_NAME": "PatchGate",
    "GIT_COMMITTER_EMAIL": "patchgate@example.invalid",
    # Patches and PR text get published; a local time zone would say where the operator is.
    "TZ": "UTC",
}


class GitError(RuntimeError):
    pass


def git(repo: Path, *args: str, env: dict[str, str] | None = None) -> str:
    full_env = {**os.environ, **_GIT_ENV, **(env or {})}
    proc = subprocess.run(
        ["git", "-c", "core.quotepath=off", "-c", "core.hooksPath=/dev/null", *args],
        cwd=repo,
        capture_output=True,
        text=True,
        env=full_env,
        check=False,
    )
    if proc.returncode != 0:
        raise GitError(f"git {' '.join(args)} failed: {proc.stderr.strip()}")
    return proc.stdout


def _with_temp_index(repo: Path, base: str, *diff_args: str) -> str:
    """Diff the working tree, untracked files included, against base without touching the index."""
    with tempfile.TemporaryDirectory() as tmp:
        env = {"GIT_INDEX_FILE": str(Path(tmp) / "index")}
        git(repo, "read-tree", base, env=env)
        git(repo, "add", "-A", env=env)
        return git(repo, "diff", "--cached", "--no-color", "--find-renames", *diff_args, base, env=env)


def diff(repo: Path, base: str) -> str:
    return _with_temp_index(repo, base)


def numstat(repo: Path, base: str) -> str:
    return _with_temp_index(repo, base, "--numstat")


def name_status(repo: Path, base: str) -> list[tuple[str, str]]:
    """[(status, path)] with status A, M, D, or R (renames are split into D old + A new)."""
    out = _with_temp_index(repo, base, "--name-status")
    changes: list[tuple[str, str]] = []
    for line in out.splitlines():
        parts = line.split("\t")
        status = parts[0][:1]
        if status == "R" and len(parts) == 3:
            changes += [("D", parts[1]), ("A", parts[2])]
        elif len(parts) >= 2:
            changes.append((status, parts[1]))
    return changes


def head(repo: Path) -> str:
    return git(repo, "rev-parse", "HEAD").strip()


def tracked_files(repo: Path, ref: str) -> list[str]:
    return [line for line in git(repo, "ls-tree", "-r", "--name-only", ref).splitlines() if line]
