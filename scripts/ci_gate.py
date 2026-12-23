"""Decide the `gate` job: pass only if every needed job succeeded.

GitHub passes `toJSON(needs)` in NEEDS_JSON. A job that failed, was cancelled or was skipped
fails the gate. Skipped counts as failure on purpose: a skipped check proves nothing.
"""

from __future__ import annotations

import json
import os
import sys


def verdict(needs: dict[str, dict[str, object]]) -> tuple[bool, list[str]]:
    if not needs:
        return False, ["no jobs to check"]
    bad = [
        f"{name}: {info.get('result')}"
        for name, info in sorted(needs.items())
        if info.get("result") != "success"
    ]
    return not bad, bad


def main() -> int:
    needs = json.loads(os.environ.get("NEEDS_JSON", "{}"))
    ok, bad = verdict(needs)
    for name, info in sorted(needs.items()):
        print(f"{name}: {info.get('result')}")
    if not ok:
        print("gate FAILED: " + ", ".join(bad), file=sys.stderr)
        return 1
    print("gate passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
