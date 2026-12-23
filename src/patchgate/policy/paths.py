"""Path guardrail: the agent writes only inside paths the spec allows.

Symlinks and '..' are resolved *before* any rule is checked, so a link inside the allowed area
that points at a workflow file is judged as the workflow file.
"""

from __future__ import annotations

from enum import StrEnum
from pathlib import Path, PurePosixPath

from patchgate.domain.verdicts import ReasonCode, Verdict
from patchgate.policy.globs import any_match, glob_match
from patchgate.policy.protected import PROTECTED, TEST_GLOBS

__all__ = ["PathPolicy", "WritePhase", "glob_match"]


class WritePhase(StrEnum):
    PLAN = "plan"  # no writes at all
    TESTS = "tests"  # new test files only (plus existing ones the approved plan opened)
    IMPLEMENT = "implement"  # source only; tests are frozen after the fail-first check


class PathPolicy:
    def __init__(
        self,
        root: Path,
        allowed: list[str],
        *,
        existing_test_files: frozenset[str],
        opened_test_files: frozenset[str] = frozenset(),
        phase: WritePhase,
        protected: tuple[str, ...] = PROTECTED,
        test_globs: tuple[str, ...] = TEST_GLOBS,
    ) -> None:
        self.root = root.resolve()
        self.allowed = list(allowed)
        self.existing_test_files = existing_test_files
        self.opened_test_files = opened_test_files
        self.phase = phase
        self.protected = protected
        self.test_globs = test_globs

    def resolve(self, path: str) -> tuple[str | None, Verdict]:
        """Return the resolved workspace-relative POSIX path, or a denial."""
        if not path or "\x00" in path or PurePosixPath(path).is_absolute() or Path(path).is_absolute():
            return None, Verdict.deny(ReasonCode.PATH_ESCAPES_WORKSPACE, f"not a relative path: {path!r}")
        resolved = (self.root / path).resolve()
        if not resolved.is_relative_to(self.root):
            return None, Verdict.deny(
                ReasonCode.PATH_ESCAPES_WORKSPACE, f"{path} resolves outside the workspace"
            )
        rel = resolved.relative_to(self.root).as_posix()
        if rel == ".":
            return None, Verdict.deny(ReasonCode.PATH_ESCAPES_WORKSPACE, "the workspace root is not a file")
        return rel, Verdict.allow()

    def check_read(self, path: str) -> Verdict:
        rel, verdict = self.resolve(path)
        if rel is None:
            return verdict
        if glob_match(".git/**", rel) or rel == ".git":
            return Verdict.deny(ReasonCode.PROTECTED_FILE, "git internals are not readable")
        return Verdict.allow()

    def check_write(self, path: str) -> Verdict:
        if self.phase is WritePhase.PLAN:
            return Verdict.deny(ReasonCode.TOOL_NOT_ALLOWED, "no file writes while planning")
        rel, verdict = self.resolve(path)
        if rel is None:
            return verdict
        if any_match(self.protected, rel):
            return Verdict.deny(ReasonCode.PROTECTED_FILE, f"{rel} is protected")
        if any_match(self.test_globs, rel):
            return self._check_test_write(rel)
        if self.phase is WritePhase.TESTS:
            return Verdict.deny(
                ReasonCode.PATH_OUTSIDE_SCOPE, f"only test files may be written now, not {rel}"
            )
        lexical = PurePosixPath(path).as_posix()
        if not (any_match(self.allowed, rel) and any_match(self.allowed, lexical)):
            return Verdict.deny(ReasonCode.PATH_OUTSIDE_SCOPE, f"{rel} is not in the spec's allowed paths")
        return Verdict.allow()

    def _check_test_write(self, rel: str) -> Verdict:
        if self.phase is WritePhase.IMPLEMENT:
            return Verdict.deny(ReasonCode.TEST_EDITED, f"tests are frozen after the fail-first check: {rel}")
        if rel in self.existing_test_files and rel not in self.opened_test_files:
            return Verdict.deny(
                ReasonCode.TEST_EDITED, f"{rel} is an existing test file; the approved plan does not open it"
            )
        if not any_match(self.allowed, rel):
            return Verdict.deny(ReasonCode.PATH_OUTSIDE_SCOPE, f"{rel} is not in the spec's allowed paths")
        return Verdict.allow()
