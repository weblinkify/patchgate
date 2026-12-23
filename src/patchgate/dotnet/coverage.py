"""Find and merge Cobertura coverage reports: a line is covered if any report hit it.

Reports come from Microsoft's "Code Coverage" collector with Format=cobertura, which names them
<machine>_<date>.cobertura.xml in a per-run folder. (coverlet.collector was dropped: it bundles a
vulnerable Microsoft.Bcl.Cryptography, CVE-2026-128145.)"""

from __future__ import annotations

from pathlib import Path

from patchgate.dotnet.safe_xml import parse_file


def find_reports(directory: Path) -> list[Path]:
    return sorted(directory.rglob("*.cobertura.xml"))


def merge_cobertura(reports: list[Path]) -> dict[tuple[str, int], bool]:
    lines: dict[tuple[str, int], bool] = {}
    for report in reports:
        root = parse_file(report)
        for cls in root.iter("class"):
            filename = cls.get("filename", "")
            for line in cls.iter("line"):
                key = (filename, int(line.get("number", "0")))
                lines[key] = lines.get(key, False) or int(line.get("hits", "0")) > 0
    return lines


def line_rate(lines: dict[tuple[str, int], bool]) -> float:
    return sum(lines.values()) / len(lines) if lines else 0.0
