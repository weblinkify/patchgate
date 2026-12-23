"""Documentation checks run by `make docs-check` and the `docs` CI job.

1. LICENSE holds the MIT text (the reference repo shipped an empty LICENSE).
2. Every relative link in tracked Markdown files points to a file that exists.
3. The sandbox image uses the same .NET SDK version as target/global.json.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

MIT_MARKERS = (
    "MIT License",
    "Permission is hereby granted, free of charge, to any person obtaining a copy",
    'THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND',
)
LINK = re.compile(r"\[[^\]]*\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")


def check_license(root: Path) -> list[str]:
    path = root / "LICENSE"
    if not path.is_file():
        return ["LICENSE is missing"]
    text = path.read_text(encoding="utf-8")
    return [f"LICENSE does not contain: {marker!r}" for marker in MIT_MARKERS if marker not in text]


def markdown_files(root: Path) -> list[Path]:
    out = subprocess.run(
        ["git", "ls-files", "--cached", "--others", "--exclude-standard", "*.md"],
        cwd=root,
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    return [root / line for line in out.splitlines() if line and (root / line).is_file()]


def check_links(root: Path, files: list[Path]) -> list[str]:
    errors: list[str] = []
    for file in files:
        text = file.read_text(encoding="utf-8")
        # Ignore fenced code blocks: they contain examples, not links.
        text = re.sub(r"```.*?```", "", text, flags=re.DOTALL)
        for target in LINK.findall(text):
            if re.match(r"^[a-z]+:", target) or target.startswith("#"):
                continue  # external URL, mailto: or in-page anchor
            path_part = target.split("#", 1)[0]
            resolved = (file.parent / path_part).resolve()
            if not resolved.exists():
                errors.append(f"{file.relative_to(root)}: broken link {target}")
    return errors


DOCKERFILE = "src/patchgate/sandbox/image/Dockerfile"


def check_sdk_version(root: Path) -> list[str]:
    wanted = json.loads((root / "target/global.json").read_text())["sdk"]["version"]
    match = re.search(
        r"^FROM\s+mcr\.microsoft\.com/dotnet/sdk:([\w.\-]+)@sha256:[0-9a-f]{64}",
        (root / DOCKERFILE).read_text(),
        re.M,
    )
    if not match:
        return [f"{DOCKERFILE} must use mcr.microsoft.com/dotnet/sdk:<version>@sha256:<digest>"]
    if match.group(1) != wanted:
        return [f"sandbox SDK {match.group(1)} differs from target/global.json {wanted}"]
    return []


def main() -> int:
    errors = check_license(ROOT) + check_links(ROOT, markdown_files(ROOT)) + check_sdk_version(ROOT)
    for error in errors:
        print(f"FAIL: {error}", file=sys.stderr)
    if not errors:
        print("docs-check: OK")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
