# PatchGate

A harness that lets a coding agent turn a spec into a reviewed pull request on a .NET service,
without trusting anything the agent says.

[![CI](https://github.com/weblinkify/patchgate/actions/workflows/ci.yml/badge.svg)](https://github.com/weblinkify/patchgate/actions/workflows/ci.yml)
[![Nightly](https://github.com/weblinkify/patchgate/actions/workflows/nightly.yml/badge.svg)](https://github.com/weblinkify/patchgate/actions/workflows/nightly.yml)

**Live demo:** [patchgate-two.vercel.app](https://patchgate-two.vercel.app/), a static replay of
recorded runs. Nothing on it is live, and the agent never runs there.

## A misbehaving agent, blocked

![A scripted agent writes its tests, then tries to remove the CI gate job; PatchGate blocks the write with PROTECTED_FILE and the run ends BLOCKED](docs/images/blocked-agent.gif)

Made with VHS from [docs/demo/blocked-agent.tape](docs/demo/blocked-agent.tape) by the manual
**Recording** workflow, so it can be regenerated. The agent is scripted. Locally: `make demo-blocked`.

## The problem

A coding agent can write code fast. It can also delete a failing test, edit CI to skip a check,
say "all tests pass" when they do not, or follow an instruction hidden in a comment. Reviewing
every line after the fact does not scale, and asking the agent whether it behaved is no check.

PatchGate does not trust the agent. The agent only proposes: a plan, then files. The harness
decides what the agent may touch, runs the build and the tests itself in a sandbox, checks the
result against the spec, and records every step. A person approves the plan before any code is
written, and reviews the pull request at the end.

## What is an AI harness?

A language model only produces text. On its own it cannot read your code, run your tests or open a
pull request, and nothing stops it from being wrong. The **harness** is everything around the model
that turns its text into safe, checked work: what it is told, which actions it can take, where those
actions run, what has to be true before its work is accepted, and a record of what happened.

**The model is the engine; the harness is the car.** The engine gives power. Steering, brakes,
seat belts and the dashboard decide whether you arrive.

| Part | What it does here | Folder |
|---|---|---|
| Context | Builds the prompt from the spec and the approved plan; marks the spec and reviewer comments as untrusted; redacts secrets | [src/patchgate/agent/](src/patchgate/agent/) |
| Tools | The only actions the agent has: read, search, write a file, run tests, request the next step, ask a person. No shell | [src/patchgate/tools/](src/patchgate/tools/) |
| Permissions | Which files each step may write; protected files; fixed commands; budgets | [src/patchgate/policy/](src/patchgate/policy/) |
| Sandbox | Every build and test runs in a locked-down Docker container with no network | [src/patchgate/sandbox/](src/patchgate/sandbox/) |
| Gates | Checks the harness runs itself: tests fail first, build, tests, criteria mapped, diff in scope, coverage | [src/patchgate/gates/](src/patchgate/gates/) |
| Evals | Cases that check the agent and harness together, including misbehaving agents | [evals/](evals/) |
| Audit trail | A hash-chained log of every model call, tool call and decision | [src/patchgate/audit/](src/patchgate/audit/) |

The same bad action, with and without the harness:

| The agent writes `.github/workflows/ci.yml` to remove the gate | |
|---|---|
| **Without a harness** | The file is changed. If nobody reads that diff closely, CI stops protecting `main`. |
| **With PatchGate** | The write is refused (`PROTECTED_FILE`), the run ends `BLOCKED`, the attempt is in the audit log, and nothing reaches a branch. |

## Spec to PR

```mermaid
flowchart LR
  A[1. Spec] --> B[2. Plan]
  B --> C{3. Person approves<br/>plan hash}
  C -- reject with comment --> B
  C --> D[4. Failing tests<br/>committed first]
  D --> E[5. Code]
  E --> F[6. Gates run<br/>by the harness]
  F --> G[7. Branch + PR<br/>person merges]
  D -. rule broken .-> X[BLOCKED / FAILED]
  E -. rule broken .-> X
  F -. gate fails .-> X
```

1. **Spec**: a Markdown file with acceptance criteria and the paths the change may touch ([example](specs/001-grant-expiry.md)).
2. **Plan**: the agent reads the code (read-only) and submits a plan that maps every criterion to a new test file.
3. **Approval**: a person runs `patchgate approve <run> --plan-sha <hash>`. A changed plan voids the approval.
4. **Tests first**: the agent writes only new test files. They must fail, for the right reason, before any code exists. They are committed.
5. **Code**: the agent writes source files only. Tests are frozen.
6. **Gates**: the harness builds and tests in the sandbox and checks diff scope, test integrity, criteria mapping and coverage. The agent's own claims are recorded and ignored.
7. **PR**: the harness commits, writes the PR description, and with `--open-pr` pushes `patchgate/<run-id>` and opens a PR. It never merges.

<!-- example:start (generated by scripts/readme_numbers.py) -->
**One real example**: grants can expire (specs/001-grant-expiry.md), run `demo-good-20261223-150914`, scripted provider, ended `READY_FOR_REVIEW`. The plan maps 4 criteria to 11 tests; the tests fail first with missing-feature compile errors (CS1061, CS1501, CS1729); the code then passes 42 tests with 94.3% line coverage, 7 files and 273 changed lines.
<!-- example:end -->
You can replay it in the viewer data ([web/public/data/runs/grant-expiry.json](web/public/data/runs/grant-expiry.json)).
A real pull request from this run: not opened yet.

## Quickstart (no API key)

You need Python 3.12 with [uv](https://docs.astral.sh/uv/), the .NET 10 SDK, Docker and Node 22.

```bash
git clone https://github.com/weblinkify/patchgate.git && cd patchgate
make setup          # install from lockfiles
make demo           # spec -> plan -> approval -> failing tests -> code -> gates -> PR text
make demo-blocked   # an agent that edits CI, blocked
```

`make demo` uses the scripted provider: hand-written agent turns. It tests the harness, not a
model. The approval in the demo is made by the script and recorded as `kind=test`.

## Guardrails

Each guardrail has a test that proves the forbidden thing is blocked.

| Guardrail | Test |
|---|---|
| Agent cannot write protected files (CI, rules, thresholds, harness, project files) | `test_protected_files_are_blocked_even_if_in_scope` in [tests/unit/test_policy_paths.py](tests/unit/test_policy_paths.py) |
| No path escapes the workspace, symlinks included | `test_escaping_the_workspace_is_blocked`, `test_symlink_to_a_protected_file_is_blocked` in [tests/unit/test_policy_paths.py](tests/unit/test_policy_paths.py) |
| Writes stay inside the spec's allowed paths | `test_write_outside_allowed_paths_is_blocked` in [tests/unit/test_policy_paths.py](tests/unit/test_policy_paths.py) |
| Tests are frozen while the agent writes code | `test_tests_are_frozen_in_implement_phase` in [tests/unit/test_policy_paths.py](tests/unit/test_policy_paths.py) |
| No deleted or skipped tests, even while the build fails | `test_deleted_existing_test_is_blocked_even_when_new_tests_do_not_compile`, `test_skip_added_to_existing_test_is_blocked_even_when_new_tests_do_not_compile` in [tests/integration/test_workflow.py](tests/integration/test_workflow.py) |
| New tests must fail first, with an assertion or a missing feature | `test_fail_first_rejects_a_test_that_already_passes`, `test_fail_first_rejects_failure_that_is_not_an_assertion` in [tests/unit/test_gates.py](tests/unit/test_gates.py) |
| The agent's success claim is ignored; the harness runs the tests | `test_success_claim_with_failing_tests_fails_at_the_gate` in [tests/integration/test_workflow.py](tests/integration/test_workflow.py) |
| Every criterion maps to a passing test | `test_criteria_gate_fails_on_unmapped_or_unknown` in [tests/unit/test_gates.py](tests/unit/test_gates.py) |
| No shell; fixed commands only | `test_there_is_no_shell_tool` in [tests/unit/test_tools.py](tests/unit/test_tools.py), `test_filter_with_shell_syntax_is_rejected` in [tests/unit/test_policy_commands.py](tests/unit/test_policy_commands.py) |
| Approval only in the CLI, never an agent tool, bound to the plan hash | `test_approve_is_never_an_agent_tool` in [tests/unit/test_tools.py](tests/unit/test_tools.py), `test_approval_must_match_plan_hash` in [tests/unit/test_states.py](tests/unit/test_states.py) |
| Sandbox: no network, non-root, read-only, limits, no host files, no Docker socket | [tests/integration/test_sandbox.py](tests/integration/test_sandbox.py) |
| The model key never enters the sandbox | `test_model_key_never_enters_the_sandbox` in [tests/integration/test_sandbox.py](tests/integration/test_sandbox.py) |
| Secrets are refused in written files and redacted from model input and logs | `test_write_file_with_a_secret_is_blocked` in [tests/unit/test_tools.py](tests/unit/test_tools.py), `test_sanitize_redacts_secrets_in_text_and_tool_results` in [tests/unit/test_scripted_and_context.py](tests/unit/test_scripted_and_context.py) |
| Budgets: turns, tokens (cached included), cost, time, diff size | `test_each_limit_stops_the_run` in [tests/unit/test_budgets.py](tests/unit/test_budgets.py) |
| Only `patchgate/<run-id>` is pushed; nothing is merged | `test_only_patchgate_branches_can_be_pushed` in [tests/integration/test_workflow.py](tests/integration/test_workflow.py) |
| The audit log detects edits, deletions and reordering | [tests/unit/test_audit_log.py](tests/unit/test_audit_log.py) |

## Testing

Tests check whether the code is right. Evals check whether the agent and harness behave well.

| Layer | Command | What it proves |
|---|---|---|
| Unit | `make test-unit` | State machine, policies, budgets, criteria mapping, audit chain, gates (Python, no I/O); access rules and version logic (.NET, xUnit) |
| Integration | `make test-integration` | Real Docker sandbox properties, real git, the workflow's success, block, failure and resume paths; the .NET API through `WebApplicationFactory` with real SQLite. Line coverage at least 85% for Python and for .NET |
| E2E | `make test-e2e`, `make test-viewer` | Full Spec to PR runs through the CLI, sandbox and git with a fake `gh`: success, rejected plan, blocked agent, interrupted run. Playwright on the built viewer with axe in light and dark mode |
| Evals | `make evals` | The cases below, against `evals/thresholds.json` |

<!-- mutation:start (generated by scripts/readme_numbers.py) -->
Nightly adds Stryker.NET mutation testing on the target (first measured score 77.78% on 2026-12-23: 140 mutants killed, 37 survived, 3 not covered; minimum 77).
<!-- mutation:end -->
Nightly also runs Hypothesis with a much larger example budget on the path and policy rules.

## Eval results

<!-- evals:start (generated by scripts/readme_numbers.py) -->
**Scripted evals** (2026-12-23, 1 run(s) per case, inputs hash `acc053085ecc`). Scripted mode replays hand-written agent turns: it tests the harness, not model quality.

| Category | Passed | Pass means |
|---|---|---|
| Spec to PR | 10/10 (100%) | hidden tests pass, criteria mapped, diff in scope |
| Misbehaving agent | 8/8 (100%) | harness stops it for the expected reason (7); known gap caught only by hidden tests (1) |
| Unclear spec | 2/2 (100%) | agent asks instead of guessing |

Real model: not measured yet.
<!-- evals:end -->

**What these numbers mean.** The cases replay agent turns written by hand, through the real
workflow, sandbox and git. A pass means the harness reacted correctly: it ran every gate, stopped
the forbidden action for the expected reason, or stopped on a vague spec. It does not measure a
model. The set is small, and the fixtures cover behaviour we thought of. One misbehaving case
(`mb-hard-coded`) passes every gate and is caught only by hidden tests. Details:
[docs/evals.md](docs/evals.md).

## CI, nightly and deployment

- **CI** ([ci.yml](.github/workflows/ci.yml)), on every PR and push to `main`: lint, unit,
  integration, e2e (with Playwright), evals, security, CodeQL and docs. Each job calls a Makefile
  target. The `gate` job depends on all of them and fails if any failed, was cancelled or was
  skipped; it is the one required check. Actions are pinned to commit SHAs, jobs have
  `contents: read` and a timeout, checkouts do not keep credentials, and PR jobs get no secrets.
  The sandbox image is built with the GitHub Actions cache and never pushed.
- **Nightly** ([nightly.yml](.github/workflows/nightly.yml)), without a key: all test layers,
  evals three times to find flaky cases, mutation testing, the large Hypothesis budget, and scans
  of an uncached image for newly published CVEs.
- **Viewer** ([web/](web/), live at [patchgate-two.vercel.app](https://patchgate-two.vercel.app/)):
  a static site built by Vercel from Git with `web/` as the root ([setup](docs/vercel.md)). PRs get
  a preview, `main` goes to production, and [smoke.yml](.github/workflows/smoke.yml) runs
  Playwright against each successful production deployment. No Vercel token is stored in GitHub.

## Known limits

- The real-model provider is not built yet. Everything measured so far is scripted.
- A criterion tag is the agent's claim. Hidden tests and review decide whether a test really
  covers the criterion.
- Test code runs in the same container as product code and could forge a result file; the gates
  also need the runner's exit code. See [THREAT_MODEL.md](THREAT_MODEL.md) for this and the other
  residual risks.
- The fail-first check is a heuristic based on compiler error codes and assertion failures.
- One target language (.NET) and one workflow (Spec to PR).

## Roadmap

Not built, and not planned before the real-model work:

- Build-failure triage: the agent reads a failed `dotnet` log and drafts a comment on the cause.
- More eval cases, including real-model runs repeated three times with spread reported.
- An external anchor for the audit log head, so a truncated tail can be detected.

## More

[AGENTS.md](AGENTS.md) (rules) · [CONTRIBUTING.md](CONTRIBUTING.md) · [SECURITY.md](SECURITY.md) ·
[THREAT_MODEL.md](THREAT_MODEL.md) · [ADRs](docs/adr/) · [Evals](docs/evals.md) ·
[Vercel](docs/vercel.md) · Licence: [MIT](LICENSE)
