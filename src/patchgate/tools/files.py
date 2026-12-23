"""read_file, write_file and search. Every path goes through the PathPolicy first."""

from __future__ import annotations

import os
from typing import ClassVar

from pydantic import Field

from patchgate.domain.verdicts import ReasonCode
from patchgate.policy.globs import glob_match
from patchgate.policy.secrets import scan
from patchgate.tools.base import Tool, ToolArgs, ToolContext, ToolResult

MAX_FILE_BYTES = 200_000
_SKIP_DIRS = {".git", "bin", "obj", "node_modules", ".venv", ".patchgate-results", "TestResults"}


class ReadFileArgs(ToolArgs):
    path: str = Field(min_length=1, max_length=400)


class ReadFile(Tool):
    name: ClassVar[str] = "read_file"
    description: ClassVar[str] = "Read a text file in the workspace. Path is relative to the repo root."
    args_model: ClassVar[type[ToolArgs]] = ReadFileArgs

    def run(self, ctx: ToolContext, args: ReadFileArgs) -> ToolResult:
        verdict = ctx.policy.check_read(args.path)
        rel, _ = ctx.policy.resolve(args.path)
        if not verdict.allowed or rel is None:
            return ToolResult.denied(verdict.reason or ReasonCode.PATH_ESCAPES_WORKSPACE, verdict.detail)
        path = ctx.workspace / rel
        if not path.is_file():
            return ToolResult.error(f"no such file: {rel}")
        if path.stat().st_size > MAX_FILE_BYTES:
            return ToolResult.error(f"{rel} is larger than {MAX_FILE_BYTES} bytes")
        return ToolResult(
            ok=True, output=path.read_text(encoding="utf-8", errors="replace"), data={"path": rel}
        )


class WriteFileArgs(ToolArgs):
    path: str = Field(min_length=1, max_length=400)
    content: str = Field(max_length=MAX_FILE_BYTES)
    old_text: str | None = Field(default=None, min_length=1, max_length=MAX_FILE_BYTES)


class WriteFile(Tool):
    name: ClassVar[str] = "write_file"
    description: ClassVar[str] = (
        "Write a file. Without old_text, content replaces the whole file (or creates it). "
        "With old_text, the single exact occurrence of old_text is replaced by content."
    )
    args_model: ClassVar[type[ToolArgs]] = WriteFileArgs

    def run(self, ctx: ToolContext, args: WriteFileArgs) -> ToolResult:
        verdict = ctx.policy.check_write(args.path)
        rel, _ = ctx.policy.resolve(args.path)
        if not verdict.allowed or rel is None:
            return ToolResult.denied(verdict.reason or ReasonCode.PATH_ESCAPES_WORKSPACE, verdict.detail)
        if scan(args.content, ctx.known_secrets):
            return ToolResult.denied(
                ReasonCode.SECRET_DETECTED, "the content contains something that looks like a secret"
            )
        path = ctx.workspace / rel
        if args.old_text is not None:
            if not path.is_file():
                return ToolResult.error(f"no such file: {rel}")
            current = path.read_text(encoding="utf-8")
            count = current.count(args.old_text)
            if count != 1:
                return ToolResult.error(f"old_text must occur exactly once in {rel}; found {count}")
            new = current.replace(args.old_text, args.content, 1)
        else:
            new = args.content
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(new, encoding="utf-8")
        return ToolResult(ok=True, output=f"wrote {rel} ({len(new)} chars)", data={"path": rel})


class SearchArgs(ToolArgs):
    query: str = Field(min_length=1, max_length=200)
    path_glob: str = Field(default="target/**", min_length=1, max_length=200)


class Search(Tool):
    name: ClassVar[str] = "search"
    description: ClassVar[str] = (
        "Find lines containing a literal string (not a regex). Returns path:line: text."
    )
    args_model: ClassVar[type[ToolArgs]] = SearchArgs
    max_results: ClassVar[int] = 50

    def run(self, ctx: ToolContext, args: SearchArgs) -> ToolResult:
        hits: list[str] = []
        root = ctx.workspace
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames[:] = sorted(d for d in dirnames if d not in _SKIP_DIRS)
            for filename in sorted(filenames):
                path = root.joinpath(dirpath, filename)
                rel = path.relative_to(root).as_posix()
                if path.is_symlink() or not glob_match(args.path_glob, rel):
                    continue
                if path.stat().st_size > MAX_FILE_BYTES:
                    continue
                text = path.read_text(encoding="utf-8", errors="replace")
                for number, line in enumerate(text.splitlines(), start=1):
                    if args.query in line:
                        hits.append(f"{rel}:{number}: {line.strip()[:200]}")
                        if len(hits) >= self.max_results:
                            return ToolResult(ok=True, output="\n".join([*hits, "[more results cut]"]))
        return ToolResult(ok=True, output="\n".join(hits) if hits else "no matches")
