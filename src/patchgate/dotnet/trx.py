"""Read VSTest TRX result files. Results are only trusted together with the runner's exit code
(see THREAT_MODEL.md): test code runs in the same container and could write a file."""

from __future__ import annotations

from pathlib import Path

from pydantic import BaseModel

from patchgate.domain.criteria import TestOutcome
from patchgate.dotnet.safe_xml import parse_file

_NS = "{http://microsoft.com/schemas/VisualStudio/TeamTest/2010}"
_OUTCOMES = {"Passed": TestOutcome.PASSED, "NotExecuted": TestOutcome.SKIPPED}


class TrxResult(BaseModel):
    name: str
    outcome: TestOutcome
    message: str = ""


def parse_trx_files(directory: Path) -> dict[str, TrxResult]:
    results: dict[str, TrxResult] = {}
    if not directory.is_dir():
        return results
    for path in sorted(directory.rglob("*.trx")):
        root = parse_file(path)
        for node in root.iter(f"{_NS}UnitTestResult"):
            name = node.get("testName", "")
            if not name:
                continue
            outcome = _OUTCOMES.get(node.get("outcome", ""), TestOutcome.FAILED)
            message_node = node.find(f"{_NS}Output/{_NS}ErrorInfo/{_NS}Message")
            message = (message_node.text or "").strip() if message_node is not None else ""
            results[name] = TrxResult(name=name, outcome=outcome, message=message[:2000])
    return results
