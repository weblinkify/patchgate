# ADR 0005: Approval is bound to the plan's hash

Status: accepted, 2026-12-23

## Context

A person approves the plan before any code is written. If the plan could change after approval,
the approval would mean nothing.

## Decision

The plan is hashed (SHA-256 over canonical JSON). `patchgate approve` must be given that hash, and
the approval is stored with it. Changing the plan voids the approval, and the run cannot leave
`AWAITING_APPROVAL` without a valid one. Approval exists only in the CLI, never as an agent tool.
Approvals made by tests and `make demo` are recorded as `kind=test`, never as a person.

## Consequences

- Tests: `test_approval_must_match_plan_hash`, `test_changing_the_plan_voids_the_approval`,
  `test_approve_is_never_an_agent_tool`.
- The reviewer has to look at the plan to get its hash, which is the point.
- The hash covers the plan, not the spec. A changed spec starts a new run.
