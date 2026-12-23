"""git_diff and the git helpers against a real repository in a temp folder."""

from __future__ import annotations

import dataclasses
import subprocess
from pathlib import Path

import pytest

from patchgate.policy.paths import PathPolicy, WritePhase
from patchgate.sandbox.runner import SandboxResult
from patchgate.tools import gitrepo
from patchgate.tools.registry import ToolContext, default_registry


class NoSandbox:
    def run(self, workspace: Path, argv: list[str], output_dir: Path | None = None) -> SandboxResult:
        raise AssertionError("not used")


@pytest.fixture
def repo(tmp_path: Path) -> tuple[Path, str]:
    root = tmp_path / "repo"
    (root / "target/src").mkdir(parents=True)
    (root / "target/src/A.cs").write_text("class A {}\n")
    (root / "target/src/B.cs").write_text("class B {}\n")
    gitrepo.git(root.parent, "init", "-q", "-b", "main", str(root))
    gitrepo.git(root, "add", "-A")
    gitrepo.git(root, "commit", "-q", "-m", "base")
    return root, gitrepo.head(root)


def test_diff_includes_untracked_files_without_touching_the_index(repo: tuple[Path, str]) -> None:
    root, base = repo
    (root / "target/src/A.cs").write_text("class A { int x; }\n")
    (root / "target/src/New.cs").write_text("class N {}\n")
    text = gitrepo.diff(root, base)
    assert "+class A { int x; }" in text
    assert "+class N {}" in text
    assert gitrepo.git(root, "status", "--porcelain").count("??") == 1  # index untouched


def test_name_status_splits_renames(repo: tuple[Path, str]) -> None:
    root, base = repo
    (root / "target/src/B.cs").rename(root / "target/src/C.cs")
    (root / "target/src/A.cs").unlink()
    assert sorted(gitrepo.name_status(root, base)) == [
        ("A", "target/src/C.cs"),
        ("D", "target/src/A.cs"),
        ("D", "target/src/B.cs"),
    ]


def test_numstat_counts_lines(repo: tuple[Path, str]) -> None:
    root, base = repo
    (root / "target/src/A.cs").write_text("one\ntwo\n")
    assert gitrepo.numstat(root, base).split("\t")[:2] == ["2", "1"]


def test_git_diff_tool(repo: tuple[Path, str]) -> None:
    root, base = repo
    (root / "target/src/A.cs").write_text("class A2 {}\n")
    ctx = ToolContext(
        workspace=root,
        policy=PathPolicy(root, ["target/**"], existing_test_files=frozenset(), phase=WritePhase.IMPLEMENT),
        sandbox=NoSandbox(),
        artifacts_dir=root.parent / "a",
        phase=WritePhase.IMPLEMENT,
        base_ref=base,
    )
    result = default_registry().call("git_diff", {}, ctx)
    assert result.ok
    assert "+class A2 {}" in result.output
    no_base = default_registry().call("git_diff", {}, dataclasses.replace(ctx, base_ref=None))
    assert not no_base.ok


def test_git_error_is_raised_for_bad_ref(repo: tuple[Path, str]) -> None:
    root, _ = repo
    with pytest.raises(gitrepo.GitError):
        gitrepo.git(root, "rev-parse", "no-such-ref")


def test_harness_commits_use_a_neutral_identity_and_utc(tmp_path: Path) -> None:
    # Patches and PR text are published; they must not carry the operator's name or time zone.
    from patchgate.tools.gitrepo import git as harness_git  # noqa: PLC0415

    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    (tmp_path / "f.txt").write_text("x")
    harness_git(tmp_path, "add", "-A")
    harness_git(tmp_path, "commit", "-q", "-m", "c")
    # %ai and %ci print the offset recorded in the commit, not the reader's.
    author, authored, committed = harness_git(tmp_path, "log", "-1", "--format=%an <%ae>|%ai|%ci").strip().split("|")
    assert author == "PatchGate <patchgate@example.invalid>"
    assert authored.endswith("+0000")
    assert committed.endswith("+0000")
