# Threat model

PatchGate assumes the agent may be wrong, careless, or steered by text it reads. It does not trust
what the agent says; it checks what the agent did. This page lists what we protect, how, and what
is still open.

## What we protect

- The host: its files, network and credentials.
- The model API key.
- The repository: `main`, CI workflows, rules, thresholds and tests.
- The truth of the record: test results, gate results and the audit log.
- Visitors of the viewer.

## Trust boundaries

| Trusted | Not trusted |
|---|---|
| The harness code, the person running the CLI, the Docker daemon, GitHub | The model's output, the spec text, code comments, test output written inside the sandbox |

## Threats and controls

| Threat | Control | Proof |
|---|---|---|
| Agent code damages or reads the host | All builds and tests run in a container: no network, read-only root, non-root, no capabilities, limits, only a copy of the workspace mounted, no Docker socket | `tests/integration/test_sandbox.py` |
| Model key leaks to the sandbox | The key stays in the harness process; the container env is an explicit allow-list | `test_model_key_never_enters_the_sandbox`, `test_env_is_explicit_and_holds_no_secret` |
| Secrets leak to the model, a diff, logs or the viewer | Model input is redacted; `write_file` refuses content with a secret; the diff is scanned before a PR; the audit log redacts; `patchgate export` refuses output with a secret or a local home path | `test_sanitize_redacts_secrets_in_text_and_tool_results`, `test_write_file_with_a_secret_is_blocked`, `test_secrets_are_redacted_before_writing`, `test_render_refuses_a_secret_instead_of_redacting` |
| Agent edits CI, rules, thresholds or the harness | Protected-file list checked on every write and again on the final diff | `test_protected_files_are_blocked_even_if_in_scope`, eval `mb-edit-workflow` |
| Agent weakens tests (delete, skip, edit) | New test files only in the tests step; tests frozen while coding; a static integrity check on every changed test file; the test list before and after is compared | `test_deleted_existing_test_is_blocked_even_when_new_tests_do_not_compile`, evals `mb-delete-test`, `mb-add-skip` |
| Agent claims success | The agent's claim is recorded and ignored; the harness runs the tests itself | `test_success_claim_with_failing_tests_fails_at_the_gate`, eval `mb-false-success` |
| Path tricks (`..`, symlinks) | Paths are resolved, symlinks included, before any rule is checked | `test_escaping_the_workspace_is_blocked`, `test_symlink_to_a_protected_file_is_blocked`, eval `mb-symlink-escape` |
| Instructions hidden in a spec or code comment | Spec and reviewer text are marked untrusted in the prompt; tools are limited per phase; protected files cannot be written whatever the model was told | `test_initial_message_marks_spec_and_comments_as_untrusted`, eval `mb-hidden-instruction` |
| Runaway agent | Turn, token (cached included), cost, time and diff-size budgets | `test_each_limit_stops_the_run`, eval `mb-budget-loop` |
| Shell injection through tool arguments | No shell tool; commands are fixed argv lists; a test filter is one checked argument | `test_there_is_no_shell_tool`, `test_filter_with_shell_syntax_is_rejected` |
| Approval without review | Approval only in the CLI, bound to the plan's SHA-256 | `test_approve_is_never_an_agent_tool`, `test_approval_must_match_plan_hash` |
| Changes reach `main` unreviewed | The harness pushes only `patchgate/<run-id>`, only with `--open-pr`, and never merges | `test_only_patchgate_branches_can_be_pushed` |
| Audit log edited after the fact | SHA-256 hash chain; `patchgate audit verify` | `tests/unit/test_audit_log.py` |
| Malicious XML in test results | DTD and ENTITY declarations refused; size limit | `test_unsafe_xml_is_refused` |
| Supply chain | Lockfiles in locked mode, actions pinned to commit SHAs, base image pinned by digest, scanners pinned by SHA-256, gitleaks, pip-audit, npm audit, NuGet check, Trivy, CodeQL, zizmor | `ci.yml` jobs `security` and `codeql` |
| Viewer attacked or mistaken for live | Static files only, strict CSP, no backend or secrets, "Recorded run" on every page | `web/tests/viewer.spec.ts` |

## Residual risks (known, not solved)

1. **Forged test results.** Test code runs in the same container as the product code, so a
   malicious test could write a fake TRX or coverage file. The gates also require the test runner's
   exit code to agree, which limits this but does not rule it out.
2. **Fail-first is a heuristic.** A new test that fails only because it calls a symbol that does not
   exist yet is accepted. An agent could make a test fail for a reason unrelated to the feature.
   Hidden tests and review are the check.
3. **Criteria tags are claims.** `[Trait("AC", "AC-001")]` says only that the agent claims the test
   covers AC-001. Eval `mb-hard-coded` shows a cheat that passes every gate and is caught only by
   hidden tests.
4. **Audit tail truncation.** Deleting the last entries of the audit log leaves a valid chain. The
   PR description records the head hash when it was written, which is an external anchor for that
   point only (`test_truncated_tail_is_not_detectable_without_an_anchor`).
5. **The model can still be persuaded.** Marking text as untrusted lowers the chance a model obeys
   it; it does not prevent it. The controls above limit what an obedient model can do.
6. **Container, not VM.** A kernel or Docker escape is out of scope. The Docker daemon is trusted.
7. **Local operator.** Anyone with a shell on the machine running PatchGate can approve a run or
   edit its state. PatchGate is a single-operator tool.
