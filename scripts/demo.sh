#!/usr/bin/env bash
# Offline demo: a full Spec to PR run with the scripted provider (no API key, no network for the agent).
#   scripts/demo.sh            well-behaved agent -> READY_FOR_REVIEW, PR description and patch
#   scripts/demo.sh blocked    agent that edits CI -> BLOCKED by the harness
# The approval below is made by this script and recorded as kind=test, not as a person.
set -euo pipefail

mode="${1:-good}"
case "$mode" in
  good) fixture="evals/fixtures/spec-001-grant-expiry" ;;
  blocked) fixture="evals/fixtures/misbehave-edit-workflow" ;;
  *) echo "usage: $0 [good|blocked]" >&2; exit 64 ;;
esac

if [ -n "$(git status --porcelain -- specs evals/fixtures target)" ]; then
  echo "note: runs use the last commit; uncommitted changes in specs/, evals/fixtures/ or target/ are ignored" >&2
fi

run_id="demo-${mode}-$(date +%Y%m%d-%H%M%S)"
pg() { uv run --quiet patchgate "$@"; }

echo "== 1. Spec in, agent plans (scripted turns: this tests the harness, not a model)"
pg run specs/001-grant-expiry.md --fixture "$fixture" --run-id "$run_id"
sha="$(pg status "$run_id" | sed -n 's/^Plan SHA-256: //p')"

echo
echo "== 2. Approval bound to plan SHA-256 ${sha:0:12}... (made by the demo script, recorded as kind=test)"
pg approve "$run_id" --plan-sha "$sha" --approver demo-script --automated-test

echo
echo "== 3. Tests first, then code; the harness runs every gate itself"
set +e
pg resume "$run_id"
status=$?
set -e

echo
echo "== 4. Audit log"
pg audit verify "$run_id"
if [ "$status" -eq 0 ]; then
  echo
  echo "== PR description (.patchgate/runs/$run_id/artifacts/pr.md)"
  cat ".patchgate/runs/$run_id/artifacts/pr.md"
fi
exit "$status"
