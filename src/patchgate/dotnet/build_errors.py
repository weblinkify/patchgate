"""Parse C# compiler errors from `dotnet build` / `dotnet test` output."""

from __future__ import annotations

import re

from pydantic import BaseModel

_ERROR = re.compile(
    r"^\s*(?P<file>[^\s(][^(\n]*)\((?P<line>\d+),(?P<col>\d+)\):\s+error\s+(?P<code>[A-Z]{2,}\d+):\s+(?P<msg>.*?)(?:\s+\[[^\]]*\])?\s*$",
    re.MULTILINE,
)


class BuildError(BaseModel):
    file: str
    line: int
    code: str
    message: str


def _relative(path: str) -> str:
    path = path.strip().replace("\\", "/")
    return path.removeprefix("/work/")


def parse_build_errors(output: str) -> list[BuildError]:
    seen: set[tuple[str, int, str, str]] = set()
    errors: list[BuildError] = []
    for match in _ERROR.finditer(output):
        key = (_relative(match["file"]), int(match["line"]), match["code"], match["msg"])
        if key in seen:
            continue
        seen.add(key)
        errors.append(BuildError(file=key[0], line=key[1], code=key[2], message=key[3]))
    return errors
