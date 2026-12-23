"""Merge Coverlet cobertura reports: a line is covered if any report hit it."""

from __future__ import annotations

from pathlib import Path

from patchgate.dotnet.safe_xml import parse_file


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
