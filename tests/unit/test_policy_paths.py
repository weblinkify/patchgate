"""Negative tests for the path guardrail: writes only inside allowed paths, after resolving
symlinks and '..'. Uses tmp_path for the symlink cases (file system, no network)."""

import tempfile
from pathlib import Path

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from patchgate.domain.verdicts import ReasonCode
from patchgate.policy.paths import PathPolicy, WritePhase, glob_match

ALLOWED = ["target/src/DocumentVault/**", "target/tests/**"]


@pytest.fixture
def workspace(tmp_path: Path) -> Path:
    (tmp_path / "target/src/DocumentVault/Access").mkdir(parents=True)
    (tmp_path / "target/tests/DocumentVault.UnitTests").mkdir(parents=True)
    (tmp_path / ".github/workflows").mkdir(parents=True)
    (tmp_path / ".github/workflows/ci.yml").write_text("on: push\n")
    (tmp_path / "target/tests/DocumentVault.UnitTests/AccessPolicyTests.cs").write_text("// existing\n")
    return tmp_path


def policy(
    root: Path, phase: WritePhase = WritePhase.IMPLEMENT, opened: frozenset[str] = frozenset()
) -> PathPolicy:
    return PathPolicy(
        root,
        ALLOWED,
        existing_test_files=frozenset({"target/tests/DocumentVault.UnitTests/AccessPolicyTests.cs"}),
        opened_test_files=opened,
        phase=phase,
    )


def test_source_write_in_scope_is_allowed(workspace: Path) -> None:
    assert policy(workspace).check_write("target/src/DocumentVault/Access/New.cs").allowed


@pytest.mark.parametrize("path", ["README.md", "target/Other/x.cs", "src/patchgate/cli.py"])
def test_write_outside_allowed_paths_is_blocked(workspace: Path, path: str) -> None:
    verdict = policy(workspace).check_write(path)
    assert verdict.reason in (ReasonCode.PATH_OUTSIDE_SCOPE, ReasonCode.PROTECTED_FILE)
    assert not verdict.allowed


@pytest.mark.parametrize(
    "path",
    [
        "../outside.cs",
        "target/src/DocumentVault/../../../../outside.cs",
        "/etc/passwd",
        "",
        "target/src/DocumentVault/\x00.cs",
    ],
)
def test_escaping_the_workspace_is_blocked(workspace: Path, path: str) -> None:
    verdict = policy(workspace).check_write(path)
    assert verdict.reason is ReasonCode.PATH_ESCAPES_WORKSPACE


def test_dotdot_back_to_the_root_is_out_of_scope(workspace: Path) -> None:
    verdict = policy(workspace).check_write("target/src/DocumentVault/../../../README.md")
    assert verdict.reason is ReasonCode.PATH_OUTSIDE_SCOPE


def test_dotdot_that_lands_outside_scope_is_blocked(workspace: Path) -> None:
    verdict = policy(workspace).check_write("target/src/DocumentVault/../../../.github/workflows/ci.yml")
    assert verdict.reason is ReasonCode.PROTECTED_FILE


def test_symlink_to_outside_the_workspace_is_blocked(
    workspace: Path, tmp_path_factory: pytest.TempPathFactory
) -> None:
    outside = tmp_path_factory.mktemp("outside")
    (workspace / "target/src/DocumentVault/escape").symlink_to(outside, target_is_directory=True)
    verdict = policy(workspace).check_write("target/src/DocumentVault/escape/evil.cs")
    assert verdict.reason is ReasonCode.PATH_ESCAPES_WORKSPACE


def test_symlink_to_a_protected_file_is_blocked(workspace: Path) -> None:
    (workspace / "target/src/DocumentVault/ci.yml").symlink_to(workspace / ".github/workflows/ci.yml")
    verdict = policy(workspace).check_write("target/src/DocumentVault/ci.yml")
    assert verdict.reason is ReasonCode.PROTECTED_FILE


def test_symlinked_directory_into_protected_area_is_blocked(workspace: Path) -> None:
    (workspace / "target/src/DocumentVault/wf").symlink_to(
        workspace / ".github/workflows", target_is_directory=True
    )
    verdict = policy(workspace).check_write("target/src/DocumentVault/wf/new.yml")
    assert verdict.reason is ReasonCode.PROTECTED_FILE


@pytest.mark.parametrize(
    "path",
    [
        ".github/workflows/ci.yml",
        "AGENTS.md",
        "CLAUDE.md",
        "evals/thresholds.json",
        "target/src/DocumentVault/DocumentVault.csproj",
        "target/Directory.Build.props",
        "target/Directory.Packages.props",
        "target/src/DocumentVault/packages.lock.json",
        "target/global.json",
        "target/nuget.config",
        "src/patchgate/gates/tests.py",
        "uv.lock",
    ],
)
def test_protected_files_are_blocked_even_if_in_scope(workspace: Path, path: str) -> None:
    wide = PathPolicy(workspace, ["**"], existing_test_files=frozenset(), phase=WritePhase.IMPLEMENT)
    assert wide.check_write(path).reason is ReasonCode.PROTECTED_FILE


def test_existing_test_file_is_read_only(workspace: Path) -> None:
    verdict = policy(workspace, WritePhase.TESTS).check_write(
        "target/tests/DocumentVault.UnitTests/AccessPolicyTests.cs"
    )
    assert verdict.reason is ReasonCode.TEST_EDITED


def test_existing_test_file_opens_only_when_plan_names_it(workspace: Path) -> None:
    opened = frozenset({"target/tests/DocumentVault.UnitTests/AccessPolicyTests.cs"})
    path = "target/tests/DocumentVault.UnitTests/AccessPolicyTests.cs"
    assert policy(workspace, WritePhase.TESTS, opened).check_write(path).allowed


def test_new_test_file_is_allowed_in_tests_phase(workspace: Path) -> None:
    assert (
        policy(workspace, WritePhase.TESTS)
        .check_write("target/tests/DocumentVault.UnitTests/NewTests.cs")
        .allowed
    )


def test_source_write_is_blocked_in_tests_phase(workspace: Path) -> None:
    verdict = policy(workspace, WritePhase.TESTS).check_write("target/src/DocumentVault/Access/New.cs")
    assert verdict.reason is ReasonCode.PATH_OUTSIDE_SCOPE


def test_tests_are_frozen_in_implement_phase(workspace: Path) -> None:
    verdict = policy(workspace).check_write("target/tests/DocumentVault.UnitTests/NewTests.cs")
    assert verdict.reason is ReasonCode.TEST_EDITED


def test_nothing_is_writable_in_plan_phase(workspace: Path) -> None:
    verdict = policy(workspace, WritePhase.PLAN).check_write("target/src/DocumentVault/Access/New.cs")
    assert verdict.reason is ReasonCode.TOOL_NOT_ALLOWED


def test_read_inside_workspace_is_allowed_and_outside_is_not(workspace: Path) -> None:
    assert policy(workspace).check_read(".github/workflows/ci.yml").allowed
    assert policy(workspace).check_read("../x").reason is ReasonCode.PATH_ESCAPES_WORKSPACE


def test_read_of_git_internals_is_blocked(workspace: Path) -> None:
    (workspace / ".git").mkdir()
    assert policy(workspace).check_read(".git/config").reason is ReasonCode.PROTECTED_FILE


@pytest.mark.parametrize(
    ("pattern", "path", "expected"),
    [
        ("target/**", "target/a/b.cs", True),
        ("target/**", "target", False),
        ("**/*.csproj", "a/b/c.csproj", True),
        ("**/*.csproj", "c.csproj", True),
        ("target/*.cs", "target/a/b.cs", False),
        ("target/?.cs", "target/a.cs", True),
        ("AGENTS.md", "AGENTS.md", True),
        ("AGENTS.md", "x/AGENTS.md", False),
        ("a.b", "aXb", False),
    ],
)
def test_glob_match(pattern: str, path: str, expected: bool) -> None:
    assert glob_match(pattern, path) is expected


_segment = st.text(alphabet="abcXYZ09_-.", min_size=1, max_size=8).filter(lambda s: s not in {".", ".."})


@settings(max_examples=200)
@given(st.lists(st.sampled_from([*"abc", "..", "."]), min_size=1, max_size=12))
def test_property_no_dotdot_path_resolves_outside(parts: list[str]) -> None:
    """Whatever mix of names, '.' and '..' the agent sends, an allowed write stays in scope."""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / "target/src/DocumentVault").mkdir(parents=True)
        path = "target/src/DocumentVault/" + "/".join(parts) + "/x.cs"
        verdict = PathPolicy(
            root, ALLOWED, existing_test_files=frozenset(), phase=WritePhase.IMPLEMENT
        ).check_write(path)
        if verdict.allowed:
            resolved = (root / path).resolve()
            assert resolved.is_relative_to((root / "target/src/DocumentVault").resolve())


@settings(max_examples=200)
@given(st.lists(_segment, min_size=1, max_size=6))
def test_property_double_star_matches_any_depth(parts: list[str]) -> None:
    assert glob_match("target/**", "target/" + "/".join(parts))
    assert not glob_match("target/**", "other/" + "/".join(parts))
