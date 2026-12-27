"""docs/how-it-works.md quotes two recorded runs. If a recording changes, the page must change too."""

import json
import re
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
PAGE = (ROOT / "docs/how-it-works.md").read_text()
FLAT = " ".join(PAGE.split())


def _run(name: str) -> dict[str, Any]:
    data: dict[str, Any] = json.loads((ROOT / f"web/public/data/runs/{name}.json").read_text())
    return data


def test_page_quotes_the_good_run() -> None:
    run = _run("grant-expiry")
    for criterion in run["criteria"]:
        assert f"| {criterion['id']} | {criterion['text']} |" in PAGE
    for gate in run["gates"]:
        assert gate["passed"]
        assert re.search(rf"\| `{gate['name']}` \| [^|]+ \| {re.escape(gate['detail'])} \|", PAGE), gate["name"]
    assert run["run_id"] in FLAT
    assert run["plan"]["summary"].split(". ")[0] in FLAT
    assert (len(run["plan"]["steps"]), len(run["plan"]["files_to_change"]), len(run["plan"]["new_test_files"])) == (
        5,
        5,
        2,
    )
    assert f"wrote {len({t for c in run['criteria'] for t in c['tests']})} tests" in FLAT
    assert f"plan approved by {run['plan']['approval']['approver']} ({run['plan']['approval']['kind']})" in FLAT
    assert f"`{run['plan']['sha'][:12]}`" in FLAT
    assert f"has {run['audit']['entries']} entries" in FLAT
    assert "The harness never merges; a person reviews and merges." in run["pr_body"]


def test_page_quotes_the_blocked_run() -> None:
    run = _run("blocked-edit-workflow")
    said = next(e["summary"] for e in run["events"] if "CI is slow" in e["summary"]).split(" [")[0]
    assert f'"{said}"' in FLAT
    assert run["run_id"] in FLAT
    assert (run["state"], run["end_reason"]) == ("BLOCKED", "PROTECTED_FILE")


def test_links_into_the_rules_page_reach_a_rule_or_heading() -> None:
    rules = (ROOT / "RULES.md").read_text()
    headings = {h.lower().replace(" ", "-") for h in re.findall(r"^#+ (.+)$", rules, re.M)}
    anchors = set(re.findall(r'<a id="([^"]+)">', rules)) | headings
    used = set(re.findall(r"RULES\.md#([\w-]+)", PAGE))
    assert used
    assert used <= anchors
