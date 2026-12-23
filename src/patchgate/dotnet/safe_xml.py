"""Parse XML written inside the sandbox. Code the agent wrote produced these files, so refuse
DTDs and entities (entity-expansion attacks) and very large files before parsing."""

from __future__ import annotations

import xml.etree.ElementTree as ET  # input is pre-checked below for DTDs and entities
from pathlib import Path

MAX_BYTES = 20 * 1024 * 1024


class UnsafeXmlError(ValueError):
    pass


def parse_file(path: Path) -> ET.Element:
    if path.stat().st_size > MAX_BYTES:
        raise UnsafeXmlError(f"{path.name} is larger than {MAX_BYTES} bytes")
    text = path.read_text(encoding="utf-8-sig", errors="replace")
    if "<!DOCTYPE" in text or "<!ENTITY" in text:
        raise UnsafeXmlError(f"{path.name} contains a DTD or entity declaration")
    return ET.fromstring(text)  # noqa: S314
