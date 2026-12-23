"""Merge Coverlet cobertura reports and fail if line coverage is below a minimum.

Coverlet writes one report per test project. A line counts as covered if any report hit it,
so unit and integration tests are measured together, as the spec asks.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from patchgate.dotnet.coverage import line_rate, merge_cobertura


def merge(reports: list[Path]) -> dict[tuple[str, int], bool]:
    return merge_cobertura(reports)


def rate(lines: dict[tuple[str, int], bool]) -> float:
    return line_rate(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--min", type=float, required=True, help="minimum line coverage in percent")
    parser.add_argument("--out", type=Path, help="write {'line_rate': ...} here")
    args = parser.parse_args(argv)

    reports = sorted(args.directory.rglob("coverage.cobertura.xml"))
    if not reports:
        print(f"no coverage reports under {args.directory}", file=sys.stderr)
        return 1
    percent = rate(merge(reports)) * 100
    if args.out:
        args.out.write_text(json.dumps({"line_rate": round(percent, 2), "reports": len(reports)}) + "\n")
    print(f".NET line coverage (unit + integration, {len(reports)} reports): {percent:.1f}%")
    if percent < args.min:
        print(f"FAIL: below the {args.min:.0f}% minimum", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
