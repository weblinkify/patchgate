"""Markdown specs with acceptance criteria (AC-001 ...) and the paths the agent may write."""

from __future__ import annotations

import hashlib
import re
from pathlib import PurePosixPath

from pydantic import BaseModel, ConfigDict

CRITERION_ID = re.compile(r"^AC-\d{3}$")
_CRITERION_LINE = re.compile(r"^\s*[-*]\s+\**(AC-\d{3})\**\s*[:.-]\s*\**\s*(.+?)\s*$")
_BULLET = re.compile(r"^\s*[-*]\s+(.+?)\s*$")


class SpecError(ValueError):
    """The spec cannot be used as written. The message says what to fix."""


class Criterion(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: str
    text: str


class Spec(BaseModel):
    model_config = ConfigDict(frozen=True)

    title: str
    text: str
    criteria: list[Criterion]
    allowed_paths: list[str]
    open_questions: list[str] = []

    @property
    def sha256(self) -> str:
        return hashlib.sha256(self.text.encode("utf-8")).hexdigest()

    @property
    def criterion_ids(self) -> list[str]:
        return [c.id for c in self.criteria]


def _sections(text: str) -> dict[str, list[str]]:
    sections: dict[str, list[str]] = {}
    current: list[str] | None = None
    for line in text.splitlines():
        heading = re.match(r"^##\s+(.+?)\s*$", line)
        if heading:
            current = sections.setdefault(heading.group(1).strip().lower(), [])
        elif current is not None:
            current.append(line)
    return sections


def _check_relative(pattern: str) -> None:
    path = PurePosixPath(pattern)
    if path.is_absolute() or ".." in path.parts or pattern.startswith("~"):
        raise SpecError(f"allowed path must be relative and stay inside the repo: {pattern}")


def parse_spec(text: str) -> Spec:
    title_match = re.search(r"^#\s+(.+?)\s*$", text, flags=re.MULTILINE)
    if not title_match:
        raise SpecError("spec needs a '# ' title line")
    sections = _sections(text)

    criteria: list[Criterion] = []
    for line in sections.get("acceptance criteria", []):
        match = _CRITERION_LINE.match(line)
        if match:
            criteria.append(Criterion(id=match.group(1), text=match.group(2).strip("* ")))
    if not criteria:
        raise SpecError(
            "spec needs acceptance criteria: an '## Acceptance criteria' section "
            "with '- **AC-001**: ...' items"
        )
    ids = [c.id for c in criteria]
    duplicates = sorted({i for i in ids if ids.count(i) > 1})
    if duplicates:
        raise SpecError(f"duplicate criteria: {', '.join(duplicates)}")

    allowed: list[str] = []
    for line in sections.get("allowed paths", []):
        match = _BULLET.match(line)
        if match:
            pattern = match.group(1).strip("` ")
            _check_relative(pattern)
            allowed.append(pattern)
    if not allowed:
        raise SpecError(
            "spec needs allowed paths: an '## Allowed paths' section with at least one path pattern"
        )

    questions = [m.group(1) for line in sections.get("open questions", []) if (m := _BULLET.match(line))]
    return Spec(
        title=title_match.group(1),
        text=text,
        criteria=criteria,
        allowed_paths=allowed,
        open_questions=questions,
    )
