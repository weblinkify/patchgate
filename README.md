# PatchGate

**A robot can write computer code. PatchGate makes sure the robot follows the rules.**

[![CI](https://github.com/weblinkify/patchgate/actions/workflows/ci.yml/badge.svg)](https://github.com/weblinkify/patchgate/actions/workflows/ci.yml)
[![Nightly](https://github.com/weblinkify/patchgate/actions/workflows/nightly.yml/badge.svg)](https://github.com/weblinkify/patchgate/actions/workflows/nightly.yml)

**Live demo:** [patchgate-two.vercel.app](https://patchgate-two.vercel.app/). Click around, you cannot
break anything. It works like a video replay: it shows robot runs we saved earlier. No robot is
running there.

## See it in action

### 1. The robot breaks a rule and gets stopped

![The live demo site: clicking the blocked run shows a red box saying the agent tried to write .github/workflows/ci.yml and the PROTECTED_FILE rule stopped it](docs/images/viewer-blocked.gif)

The robot tried to change a file it must never touch. The red box shows what it tried and which rule
said **no**.

### 2. The robot follows the rules

![The live demo site: clicking the good run scrolls through its timeline, plan, tests, seven passing gates and the code change](docs/images/viewer-good.gif)

It made a plan, wrote tests, wrote the code and passed every check. Now a person can look at it.

### 3. The report card

![The live demo site: the Evals page shows 10 of 10, 8 of 8 and 2 of 2 cases passing, with one known gap marked in yellow](docs/images/viewer-evals.gif)

We gave PatchGate 20 practice cases. Some of the robots cheat on purpose. The yellow card is a trick that
PatchGate's normal checks missed. Only our extra secret tests caught it, and we show it because
being honest matters.

## What is the problem?

Imagine a robot that does your homework very fast. But sometimes it:

- says "I checked it, it's all correct!" when it is not,
- rips out the page with the hard question,
- changes the teacher's answer sheet so it gets full marks.

Robots that write code (called **AI agents**) can do the same kind of thing. So we should not just
believe them. We should check.

## How does PatchGate help?

PatchGate is like a careful teacher standing next to the robot. The robot can only **ask** to do
things. PatchGate decides if the answer is yes or no.

1. 📝 **A person writes what they want.** This is called a *spec*.
2. 🗺️ **The robot makes a plan.** It cannot write any code yet.
3. 👍 **A person says yes to the plan.** If the plan changes, they must be asked again.
4. ❓ **The robot writes the tests first.** They must fail, because the code does not exist yet.
5. 🔨 **The robot writes the code.** It cannot change the tests now.
6. 🔍 **PatchGate checks everything itself.** It does not care if the robot says "it works!"
7. 🙋 **A person looks at the result** and decides whether to use it. PatchGate never decides that alone.

If the robot breaks a rule, PatchGate stops it and writes down what happened.

## Try it on your computer

This part is easier with a grown-up who writes code. You need
[uv](https://docs.astral.sh/uv/) with Python 3.12, the .NET 10 SDK, Docker and Node 22. You do not need an
API key (a secret password for an AI service).

```bash
git clone https://github.com/weblinkify/patchgate.git && cd patchgate
make setup          # get everything ready
make demo           # watch the robot follow the rules
make demo-blocked   # watch the robot get stopped
```

The robot in these demos is an actor: it reads lines that we wrote. That lets us test the *teacher*
(PatchGate), not how clever a robot is. In the demo, a script says yes to the plan, not a person, and
the record says so (`kind=test`).

## Word helper

| Word | What it means |
|---|---|
| **Agent** | A robot helper made of software. Here, it writes code. |
| **Harness** | Everything around the robot that keeps it safe. PatchGate is a harness. |
| **Spec** | A note that says what to build. |
| **Test** | A small question that checks whether the code is right. |
| **Gate** | A checkpoint. No pass, no entry. |
| **Sandbox** | A locked play area with no internet, where the code runs safely. |
| **Pull request (PR)** | "Here is my work, please check it before we use it." |
| **Eval** | A practice case that shows whether the robot and PatchGate behave well. |

## What it cannot do yet

- It has not been tried with a real AI robot yet, only with our actor robot.
- A sneaky robot can still pass the normal checks sometimes. That is why a person must look at the end.
- It only works with one kind of code (.NET) and one job (from spec to pull request).

# For grown-ups and engineers

The exact details are here. Click a line to open it.

<details>
<summary><b>What is an AI harness, and where is each part?</b></summary>

A language model only produces text. The **harness** is everything around it that turns the text into
safe, checked work. **The model is the engine; the harness is the car**, with the steering, brakes and
seat belts.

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

</details>

<details>
<summary><b>Spec to PR, step by step</b></summary>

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

</details>

<details>
<summary><b>The blocked agent in the terminal</b></summary>

![A scripted agent writes its tests, then tries to remove the CI gate job; PatchGate blocks the write with PROTECTED_FILE and the run ends BLOCKED](docs/images/blocked-agent.gif)

Made with VHS from [docs/demo/blocked-agent.tape](docs/demo/blocked-agent.tape) by the manual
**Recording** workflow, so it can be regenerated. The agent is scripted. Locally: `make demo-blocked`.

</details>

<details>
<summary><b>Guardrails and the tests that prove them</b></summary>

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

</details>

<details>
<summary><b>Testing</b></summary>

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

</details>

<details>
<summary><b>Eval results</b></summary>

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

</details>

<details>
<summary><b>CI, nightly and deployment</b></summary>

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

</details>

<details>
<summary><b>Known limits</b></summary>

- The real-model provider is not built yet. Everything measured so far is scripted.
- A criterion tag is the agent's claim. Hidden tests and review decide whether a test really
  covers the criterion.
- Test code runs in the same container as product code and could forge a result file; the gates
  also need the runner's exit code. See [THREAT_MODEL.md](THREAT_MODEL.md) for this and the other
  residual risks.
- The fail-first check is a heuristic based on compiler error codes and assertion failures.
- One target language (.NET) and one workflow (Spec to PR).

</details>

<details>
<summary><b>Roadmap</b></summary>

Not built, and not planned before the real-model work:

- Build-failure triage: the agent reads a failed `dotnet` log and drafts a comment on the cause.
- More eval cases, including real-model runs repeated three times with spread reported.
- An external anchor for the audit log head, so a truncated tail can be detected.

</details>

<details>
<summary><b>How the demo site GIFs are made</b></summary>

[docs/demo/record_viewer.py](docs/demo/record_viewer.py) opens the live site in a browser and records
it. The orange dot is a drawn mouse pointer. Run it again after the site changes:

```bash
uv run --with playwright playwright install chromium   # once
uv run --script docs/demo/record_viewer.py
```

</details>

## More

[AGENTS.md](AGENTS.md) (rules) · [CONTRIBUTING.md](CONTRIBUTING.md) · [SECURITY.md](SECURITY.md) ·
[THREAT_MODEL.md](THREAT_MODEL.md) · [ADRs](docs/adr/) · [Evals](docs/evals.md) ·
[Vercel](docs/vercel.md) · Licence: [MIT](LICENSE)
