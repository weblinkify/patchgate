"""Append-only, hash-chained JSONL audit log.

Each entry stores hash = SHA-256 of its canonical JSON (without the hash), and that JSON includes
the previous entry's hash. Editing, deleting, inserting or reordering any entry breaks every later
link, and `patchgate audit verify` reports the first broken one. Dropping entries from the *end*
keeps a valid chain; to catch that, compare the head hash with one stored elsewhere
(`expected_head`). Secrets are redacted before anything is written.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Iterable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from pydantic import BaseModel

from patchgate.policy.secrets import redact

GENESIS = "0" * 64
_KIND = re.compile(r"^[a-z][a-z0-9_]{0,63}$")


def _redact_value(value: Any, known: list[str]) -> Any:
    if isinstance(value, str):
        return redact(value, known)
    if isinstance(value, dict):
        return {k: _redact_value(v, known) for k, v in value.items()}
    if isinstance(value, list | tuple):
        return [_redact_value(v, known) for v in value]
    return value


class VerifyResult(BaseModel):
    ok: bool
    entries: int
    first_bad: int | None = None
    message: str = ""
    head: str = GENESIS


class AuditLog:
    def __init__(self, path: Path, known_secrets: Iterable[str] = ()) -> None:
        self.path = path
        self.known = [s for s in known_secrets if s]
        self._seq, self._prev = self._tail()

    @staticmethod
    def compute_hash(body: dict[str, Any]) -> str:
        canonical = json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()

    def _tail(self) -> tuple[int, str]:
        if not self.path.is_file():
            return 0, GENESIS
        last: dict[str, Any] | None = None
        with self.path.open(encoding="utf-8") as handle:
            for line in handle:
                if line.strip():
                    last = json.loads(line)
        if last is None:
            return 0, GENESIS
        return int(last["seq"]) + 1, str(last["hash"])

    def append(self, kind: str, data: dict[str, Any]) -> dict[str, Any]:
        if not _KIND.match(kind):
            raise ValueError(f"audit kind must be snake_case, 1-64 chars: {kind!r}")
        body: dict[str, Any] = {
            "seq": self._seq,
            "ts": datetime.now(UTC).isoformat(),
            "kind": kind,
            "data": _redact_value(data, self.known),
            "prev": self._prev,
        }
        entry = {**body, "hash": self.compute_hash(body)}
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(entry, ensure_ascii=False, sort_keys=True) + "\n")
        self._seq += 1
        self._prev = entry["hash"]
        return entry


def verify(path: Path, expected_head: str | None = None) -> VerifyResult:
    if not path.is_file():
        return VerifyResult(ok=False, entries=0, message=f"{path} does not exist")
    prev = GENESIS
    count = 0
    with path.open(encoding="utf-8") as handle:
        for index, line in enumerate(handle):
            if not line.strip():
                continue
            try:
                entry = json.loads(line)
                body = {k: v for k, v in entry.items() if k != "hash"}
                valid = (
                    entry.get("seq") == index
                    and entry.get("prev") == prev
                    and entry.get("hash") == AuditLog.compute_hash(body)
                )
            except (json.JSONDecodeError, AttributeError, TypeError):
                valid = False
            if not valid:
                return VerifyResult(
                    ok=False, entries=count, first_bad=index, message=f"entry {index} is broken", head=prev
                )
            prev = entry["hash"]
            count += 1
    if expected_head is not None and prev != expected_head:
        return VerifyResult(
            ok=False, entries=count, message="head hash does not match the expected head", head=prev
        )
    return VerifyResult(ok=True, entries=count, head=prev)
