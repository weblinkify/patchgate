# ADR 0001: Own agent loop, no agent framework

Status: accepted, 2026-12-23

## Context

The harness must decide every step itself: which tools exist in each phase, what a tool may touch,
when a step ends, and what is written to the audit log. Agent frameworks hide the loop and add
their own retries, memory and tool calling.

## Decision

`src/patchgate/agent/loop.py` is a plain loop: ask the provider for a turn, run each tool call
through the policy, record everything, stop on a blocking reason, a phase outcome or a budget.
About 150 lines, no framework.

## Consequences

- Every decision is visible in one file and tested (`tests/unit`, `tests/integration/test_workflow.py`).
- No framework features for free: streaming, parallel tool calls and memory are not built.
- A provider only has to implement one method (`next_turn`), so the scripted and real providers
  use the same loop.
