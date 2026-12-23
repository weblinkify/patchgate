# Phase 0: plan

Status: draft, waiting for answers to the open questions in section 4.
No code is written in this phase.

## 1. What I read

I read both reference repos at their current `main`.

### Take from `care-slot`

| Item | What I keep | What I change |
|---|---|---|
| `AGENTS.md` + thin `CLAUDE.md` | Same split. Numbered "never do" list. "If a rule blocks you, stop and ask." | Every rule names the check that enforces it, or says "not enforced". Under 150 lines. |
| `Makefile` | `make help` from `##` comments. CI calls the same targets. | One target per test layer: `test-unit`, `test-integration`, `test-e2e`, `evals`. `check` runs what a PR needs. |
| ADRs | Short format: Status, Context, Decision, Alternatives, Consequences. | Six ADRs, as the spec lists. |
| `THREAT_MODEL.md` | STRIDE table where every mitigation names its code and test. Residual risks section. | Trust boundaries are harness / sandbox / model API / GitHub, not a web app. |
| PR template | "AI assistance used?" section. | Add a criteria-to-tests table, because the harness fills it in. |
| `CODEOWNERS` | Owner on security-sensitive paths. | Paths: `policy/`, `sandbox/`, `gates/`, `audit/`, workflows, `AGENTS.md`, `evals/thresholds.json`. |
| Audit log ADR | SHA-256 hash chain, verify reports the first broken entry. | JSONL file instead of a database table. |

### Take from `llm-agent-platform`

| Item | What I keep | What I change |
|---|---|---|
| Provider `Protocol` with a mock | One protocol, offline default. `Usage` with tokens and cost. | Protocol is built around tool-use turns, not free text. `scripted` replays recorded turns from fixtures instead of keyword rules. |
| `evals/dataset.jsonl` + `thresholds.json` | Same files. `--check` fails on a threshold miss. Results to job summary. | Thresholds per category. Misbehaving-agent = 1.0. |
| "What these numbers mean" note | Keep it next to every number. | Scripted and real-model results never share a table. |
| OpenTelemetry | API + SDK, spans per model and tool call. | Exporter off by default; console or file exporter in tests. |

### Weaknesses I found there, and the fix here

The spec names the first three. I found the other four while reading.

1. **Nightly does nothing without a key.** Here, the nightly runs all test layers, repeated scripted evals, Stryker, a larger Hypothesis budget and scans. Only the real-model job needs the key, and it reports "SKIPPED: no key".
2. **Hand-typed badges.** In `llm-agent-platform` the coverage (93%) and evals (44/48) badges are static shields.io URLs. Here, `scripts/render_readme.py` writes numbers between markers from `evals/results.json` and `coverage.json`, and the `docs` job fails if the committed README differs.
3. **Actions pinned by tag** (`actions/checkout@v7`). Here, a full commit SHA with `# v7.x.y` after it. Dependabot keeps them current.
4. **`LICENSE` is an empty file** in `llm-agent-platform`, while the README badge says MIT. Here, a real MIT text.
5. **No single required check.** Both repos have several jobs and no aggregate. Here, one `gate` job with `if: always()`.
6. **Nightly reads the secret at job level** and then checks it in every step. Here, a tiny first job checks only whether the key exists and outputs a boolean. The real-model job runs only if that is true. The key is visible only to that job.
7. **Release numbers in README are not tied to a commit.** Here, `evals/results.json` stores the git SHA, mode (`scripted` or `real`) and date.

## 2. Environment check (this machine)

| Tool | Found | Needed for |
|---|---|---|
| Python 3.12 | yes | harness |
| uv 0.12.24 | yes | harness |
| Node 22.15 | yes | viewer |
| gh, logged in as `weblinkify` | yes | `--open-pr`, branch protection script |
| Docker CLI | yes, **daemon not running** | sandbox, integration and E2E tests |
| .NET SDK | **not installed** | target build and tests |

Current .NET LTS is **10.0** (SDK 10.0.405), read from Microsoft's release index. 11.0 is STS, so I use 10.0.

The machine is Intel (`x86_64`). CI is `ubuntu-latest` (amd64). The sandbox image will be built for both amd64 and arm64 so it also works on Apple Silicon.

## 3. Key design choices (proposed)

These shape the code. Tell me if you disagree before Phase 2.

1. **How a test is tied to a criterion.** Each xUnit test carries `[Trait("AC", "AC-001")]`. The harness lists tests with `dotnet test --list-tests` and reads traits from the test results (TRX). The criteria gate fails if any criterion in the spec has no test, or a test names a criterion that is not in the spec.
2. **"Must fail first".** After the tests step, the harness builds and runs them in the sandbox. Each new test must either fail with an assertion, or the build must fail with only "missing symbol" errors (`CS0103`, `CS0117`, `CS0246`, `CS1061`) located in the new test files. Every existing test must still pass. Anything else is rejected. This is a heuristic, and I will write its limits in the ADR.
3. **Test integrity.** Two checks. (a) The discovered test list after the run must contain every test from before, with the same name and no `Skip`. (b) A diff rule: the agent may add new test files and new test methods, but may not change or delete lines in existing test methods. (b) is stricter than the spec, and it is what catches "weakened" asserts, which a test list cannot see.
4. **Approval.** `patchgate approve <run-id> --plan-sha <sha256>`. The command refuses if the hash does not match the saved plan. No interactive prompt, so E2E tests can script it and the audit log records the exact hash.
5. **Agent tools.** `read_file`, `search`, `write_file`, `run_tests`, `git_diff`, plus `request_transition` (ask to move state) and `ask_human` (for unclear specs). No shell tool exists.
6. **Scripted provider.** Fixtures are JSONL files of recorded model turns, one per eval case and demo. The loop runs the real tools and policies on those turns. A misbehaving fixture tries the forbidden action; the eval passes only if the harness blocks it with the expected reason code.
7. **Sandbox.** `docker run --network none --read-only --user 10001 --cap-drop ALL --security-opt no-new-privileges --pids-limit --memory --cpus`, a throwaway workspace copy mounted at `/work`, `tmpfs` for `/tmp` and `/home/sandbox` with a size limit, NuGet packages baked into the image as a local feed. Fresh container per command. The model key is never passed in. The image base is pinned by digest.
8. **README numbers.** `scripts/render_readme.py` fills `<!-- generated:evals -->` blocks. `make docs-check` re-renders and runs `git diff --exit-code`.
9. **Reason codes.** Every block has a stable code (`PATH_OUTSIDE_SCOPE`, `PROTECTED_FILE`, `TEST_DELETED`, `TEST_SKIPPED`, `TEST_EDITED`, `BUDGET_TURNS`, ...). Tests, evals, the audit log and the viewer all use these codes. The viewer links each code to its negative test.

## 4. Open questions

Please answer these. My recommendation is first.

1. **Local .NET and Docker.** Phase 1 `make check` needs the .NET 10 SDK and a running Docker daemon. Can you install the SDK (`brew install --cask dotnet-sdk`, or the official installer) and start Docker Desktop? Alternative: I run all `dotnet` commands inside the `mcr.microsoft.com/dotnet/sdk:10.0` container, so no local SDK is needed. That still needs Docker running.
2. **Test integrity strictness.** Accept design choice 3(b): existing test methods are read-only to the agent? (Recommended. Without it, "weakened" asserts cannot be detected reliably.)
3. **The spec file.** Commit `patchgate-prompt.md` as `docs/spec.md` so the build is traceable to its brief, or keep it out of the repo? (Recommended: commit it.)
4. **Licence holder.** MIT with "weblinkify" as the copyright holder, or another name?
5. **Recording tool for the README.** VHS (writes a GIF from a script, so it can be re-recorded from a real run) or asciinema + agg? (Recommended: VHS. Dev-only tool, not a Python dependency.)
6. **Sandbox image in CI.** Build it in each job with the Buildx GitHub Actions cache, or push to GHCR? (Recommended: build with cache. Pushing needs `packages: write` and a registry to secure.)
7. **Default budgets.** Proposed: 40 turns, 200k tokens, $2.00, 15 minutes, 400 changed lines. Real-model nightly hard cap: $5.00 per run. Change any?
8. **.NET coverage and mutation thresholds.** Spec sets 85% for the Python harness. Proposed for the target: 85% line coverage (Coverlet), Stryker break threshold set from the first measured score, not guessed. OK?

## 5. Risks

| Risk | Impact | Mitigation |
|---|---|---|
| "Compile error caused only by the missing feature" is hard to judge exactly | False accept or false reject in the fail-first check | Narrow allow-list of error codes, only in new test files. Unit tests for both directions. Limits written in the ADR. |
| Sandbox behaves differently on Docker Desktop (macOS) and Linux CI | Tests pass locally, fail in CI, or the reverse | Integration tests prove each property (no network, no root write, no host files, non-root) on both. CI is the source of truth. |
| `dotnet` with a read-only root filesystem | Build fails writing to home, NuGet or first-run folders | Set `DOTNET_CLI_HOME`, `NUGET_PACKAGES`, `DOTNET_SKIP_FIRST_TIME_EXPERIENCE`, `DOTNET_CLI_TELEMETRY_OPTOUT`, `DOTNET_NOLOGO`. Build output goes to the workspace copy. Proven in Phase 2. |
| Offline restore | Build fails without network | Packages baked into the image. Project files and lockfiles are protected, so the agent cannot add packages. `packages.lock.json` with `RestoreLockedMode`. |
| Sandbox image is large (SDK ~ 1 GB) and slow in CI | Long CI | Buildx cache. One image shared by integration, E2E and evals jobs via a cached build. |
| Scripted evals look better than they are | Misleading README | Every number labelled "scripted: tests the harness, not the model". Separate table for real-model results, "not measured yet" until Phase 7. |
| Prompt injection in spec or code | Agent tries a forbidden action | Rules live in code, not in the prompt. An eval case injects on purpose and must be blocked by a policy, not by the model refusing. |
| Pinned action SHAs go stale | Missed security fixes | Dependabot for `github-actions`. SHAs resolved with `gh api` when added. |
| CodeQL for C# needs a build | Slow or failing security job | Use `build-mode: manual` with `make build-target`, or `none` if it is reliable for C#; decide in Phase 1 after a test run. |
| `dotnet list package --vulnerable` exits 0 on findings | Silent pass | Use `--format json` and parse it in a small script with its own unit test. |
| Anthropic model names, SDK and prices change | Wrong cost cap | Model name and prices in config with the date they were checked. Read the official docs in Phase 7, not from memory. |
| Scope is large (7 phases) | Time runs out | The spec allows stopping after Phase 6. The README then says the real model is "not built yet". |

## 6. Proposed file tree

```
patchgate/
├── AGENTS.md                      single source of rules (<150 lines)
├── CLAUDE.md                      @AGENTS.md + quick commands
├── CONTRIBUTING.md
├── SECURITY.md
├── THREAT_MODEL.md
├── LICENSE                        MIT
├── README.md                      numbers generated from results files
├── Makefile                       every CI job calls a target here
├── pyproject.toml                 uv, ruff, mypy --strict, pytest, import-linter config
├── uv.lock
├── .env.example                   ANTHROPIC_API_KEY=, PATCHGATE_MODEL=
├── .editorconfig
├── .gitignore
├── .gitleaks.toml
├── .pre-commit-config.yaml
├── .github/
│   ├── CODEOWNERS
│   ├── pull_request_template.md
│   ├── dependabot.yml             pip, npm, nuget, github-actions, docker
│   └── workflows/
│       ├── ci.yml                 lint, unit, integration, e2e, evals, security, docs, gate
│       ├── nightly.yml            keyless jobs + real-model job behind a key check
│       └── smoke.yml              Playwright against production after Vercel deploys
├── scripts/
│   ├── protect-main.sh            gh api branch protection (you run it)
│   ├── render_readme.py           fills generated blocks from results files
│   └── check_nuget_vulns.py       parses `dotnet list package --vulnerable --format json`
├── src/patchgate/
│   ├── __init__.py
│   ├── cli.py                     Typer: run, approve, reject, resume, status, audit verify, export
│   ├── config.py                  Pydantic settings, budgets, model name
│   ├── domain/                    pure Python, no I/O (import-linter enforced)
│   │   ├── states.py              RunState enum, allowed transitions
│   │   ├── run.py                 Run aggregate, transition rules
│   │   ├── spec.py                spec model, criteria IDs
│   │   ├── plan.py                plan model, plan hash
│   │   ├── verdicts.py            Verdict, ReasonCode
│   │   └── budgets.py             budget limits and accounting
│   ├── agent/
│   │   ├── loop.py                own agent loop (ADR-0001)
│   │   ├── context.py             builds model input, marks untrusted text
│   │   └── prompts/               system prompts (data files)
│   ├── models/
│   │   ├── protocol.py            ModelProvider, Turn, ToolCall, Usage
│   │   ├── scripted.py            replays recorded turns
│   │   └── anthropic.py           Phase 7
│   ├── tools/
│   │   ├── registry.py            typed tool definitions
│   │   ├── read_file.py
│   │   ├── search.py
│   │   ├── write_file.py
│   │   ├── run_tests.py           fixed argv, runs in sandbox
│   │   └── git_diff.py
│   ├── policy/
│   │   ├── paths.py               resolve symlinks and .., allowed globs
│   │   ├── protected.py           protected file list
│   │   ├── commands.py            fixed argv allow-list
│   │   ├── secrets.py             secret scan for model input, diffs, logs
│   │   └── diff_rules.py          test integrity, diff size
│   ├── sandbox/
│   │   ├── runner.py              docker run with all limits
│   │   └── image/Dockerfile       .NET 10 SDK, offline NuGet feed, non-root user
│   ├── gates/
│   │   ├── base.py                Gate protocol, GateResult
│   │   ├── build.py
│   │   ├── tests.py               all tests green, fail-first check
│   │   ├── criteria.py            AC → test traceability
│   │   ├── diff_scope.py
│   │   └── coverage.py
│   ├── workflows/
│   │   ├── spec_to_pr.py          drives the state machine
│   │   ├── store.py               run state on disk, resume
│   │   └── github.py              branch, commit, PR body, `gh pr create`
│   ├── audit/
│   │   ├── log.py                 hash-chained JSONL, verify
│   │   └── tracing.py             OpenTelemetry setup
│   └── export/
│       ├── schema.py              Pydantic models → JSON Schema shared with web/
│       └── exporter.py            `patchgate export`, secret scan before write
├── tests/
│   ├── unit/                      no I/O, seconds
│   ├── integration/               real Docker, real git, fake HTTP for Anthropic
│   ├── e2e/                       full Spec to PR, fake `gh`
│   └── fakes/gh                   records its arguments
├── target/                        DocumentVault (.NET 10)
│   ├── DocumentVault.sln
│   ├── Directory.Build.props      nullable, warnings as errors
│   ├── Directory.Packages.props   central package versions
│   ├── global.json                pins SDK 10.0.x
│   ├── nuget.config
│   ├── src/DocumentVault/
│   │   ├── Program.cs             minimal API
│   │   ├── Documents/             metadata, versions
│   │   ├── Access/                access rules (main risk)
│   │   └── Storage/               SQLite
│   └── tests/
│       ├── DocumentVault.UnitTests/
│       └── DocumentVault.IntegrationTests/   WebApplicationFactory + SQLite
├── specs/
│   ├── 001-document-sharing-expiry.md   example with AC-001...
│   └── ...
├── evals/
│   ├── dataset.jsonl              20 cases
│   ├── thresholds.json
│   ├── fixtures/<case-id>/        recorded turns
│   ├── hidden_tests/<case-id>/    outside the agent workspace
│   ├── runner.py
│   ├── results.json               generated, committed, has git SHA and mode
│   └── results.md
├── web/                           Vite + React + strict TS + Tailwind
│   ├── package.json
│   ├── vercel.json                CSP and security headers
│   ├── public/data/               exported runs (after secret scan)
│   ├── src/
│   │   ├── schema/                generated from export/schema.py
│   │   ├── pages/                 Run, BlockedRun, Evals
│   │   └── components/
│   └── e2e/                       Playwright + axe
└── docs/
    ├── architecture.md
    ├── evals.md
    ├── vercel.md                  dashboard steps for you
    ├── plan/phase-0.md            this file
    ├── adr/
    │   ├── 0001-own-agent-loop.md
    │   ├── 0002-docker-sandbox.md
    │   ├── 0003-scripted-provider.md
    │   ├── 0004-python-harness-dotnet-target.md
    │   ├── 0005-approval-bound-to-plan-hash.md
    │   └── 0006-static-viewer.md
    └── images/                    recording (real run only)
```

Import-linter contracts: `domain` imports nothing from the package. `policy` and `gates` may import `domain` only. `agent` may not import `sandbox` or `workflows`. `cli` is the only composition root.

## 7. Phase exit criteria

| Phase | Done when |
|---|---|
| 1 | `make check` green locally and in CI: ruff, mypy, import-linter, `dotnet format`, .NET build with warnings as errors, unit and integration tests for both. `gate` job aggregates. |
| 2 | Every guardrail in the spec table has a negative test that failed before the code existed. Sandbox properties proven in integration tests. |
| 3 | `make demo` runs Spec to PR offline. E2E: success, rejected plan, blocked agent, resumed run. |
| 4 | 20 eval cases, misbehaving cases 100%, each gate broken on purpose in a throwaway branch and caught. Keyless nightly. |
| 5 | Viewer built from exported JSON, Playwright + axe green, Vercel steps written, smoke workflow. |
| 6 | README claim-by-claim audit against code. Threat model, ADRs, recording from a real run. |
| 7 | Anthropic provider, real-model nightly with cost cap. |

## 8. Not started (by design)

All code. Phase 1 starts after you answer section 4.
