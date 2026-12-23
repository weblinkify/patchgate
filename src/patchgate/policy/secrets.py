"""Secret scanning for model input, diffs and logs. Known values (the real model key) are matched
exactly; common key shapes are matched by pattern."""

from __future__ import annotations

import re
from collections.abc import Iterable

from pydantic import BaseModel

_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("anthropic_key", re.compile(r"sk-ant-[A-Za-z0-9_\-]{20,}")),
    ("openai_key", re.compile(r"sk-(?:proj-)?[A-Za-z0-9]{32,}")),
    ("github_token", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{36,}\b")),
    ("github_pat", re.compile(r"\bgithub_pat_[A-Za-z0-9_]{40,}\b")),
    ("aws_access_key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("private_key", re.compile(r"-----BEGIN (?:[A-Z ]+ )?PRIVATE KEY-----")),
    ("bearer_token", re.compile(r"(?i)\bbearer\s+[A-Za-z0-9._\-]{20,}")),
    (
        "assigned_secret",
        re.compile(r"(?i)\b(?:api[_-]?key|secret|token|password|passwd)\b\s*[:=]\s*['\"]?([^\s'\"]{12,})"),
    ),
)
_MIN_KNOWN_LENGTH = 8
REDACTED = "[REDACTED]"


class Finding(BaseModel):
    kind: str
    start: int
    end: int


def scan(text: str, known: Iterable[str] = ()) -> list[Finding]:
    findings: list[Finding] = []
    for value in known:
        if len(value) < _MIN_KNOWN_LENGTH:
            continue
        start = text.find(value)
        while start != -1:
            findings.append(Finding(kind="known_value", start=start, end=start + len(value)))
            start = text.find(value, start + 1)
    for kind, pattern in _PATTERNS:
        for match in pattern.finditer(text):
            findings.append(Finding(kind=kind, start=match.start(), end=match.end()))
    return sorted(findings, key=lambda f: (f.start, -f.end))


def redact(text: str, known: Iterable[str] = ()) -> str:
    findings = scan(text, known)
    if not findings:
        return text
    out: list[str] = []
    cursor = 0
    for finding in findings:
        if finding.start < cursor:
            # Overlaps the span just redacted: widen that span, or the rest of this finding leaks.
            cursor = max(cursor, finding.end)
            continue
        out.append(text[cursor : finding.start])
        out.append(REDACTED)
        cursor = finding.end
    out.append(text[cursor:])
    return "".join(out)
