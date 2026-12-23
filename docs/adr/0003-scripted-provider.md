# ADR 0003: Scripted provider for tests, demo and evals

Status: accepted, 2026-12-23

## Context

The harness has to be tested end to end, in CI and on a fresh clone, without an API key, without
cost and with the same result every time. A real model cannot be made to misbehave on demand.

## Decision

`ScriptedProvider` replays agent turns written by hand as data (`evals/fixtures/*/turns.json`).
It implements the same provider protocol as a real model. Token counts are estimated and cost is 0.

## Consequences

- `make demo`, the E2E tests and the evals run offline and deterministically.
- Scripted results test the harness, not a model. Every page and table that shows them says so,
  and scripted and real-model results are never mixed in one table.
- The fixtures cover the behaviour we thought of. Real-model runs are the check on that.
