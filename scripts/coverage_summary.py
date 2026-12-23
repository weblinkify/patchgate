"""Print a Markdown coverage summary for the CI job summary, from the files `make test-integration` writes."""

from __future__ import annotations

import json
from pathlib import Path

COV_DIR = Path(".artifacts/coverage")


def summary(cov_dir: Path) -> str:
    rows = [
        "### Line coverage (unit + integration)",
        "",
        "| Language | Coverage | Minimum |",
        "|---|---|---|",
    ]
    python = cov_dir / "python.json"
    if python.is_file():
        percent = json.loads(python.read_text())["totals"]["percent_covered"]
        rows.append(f"| Python | {percent:.1f}% | 85% |")
    else:
        rows.append("| Python | not measured | 85% |")
    dotnet = cov_dir / "dotnet.json"
    if dotnet.is_file():
        rows.append(f"| .NET | {json.loads(dotnet.read_text())['line_rate']:.1f}% | 85% |")
    else:
        rows.append("| .NET | not measured | 85% |")
    return "\n".join(rows)


if __name__ == "__main__":
    print(summary(COV_DIR))
