# AGENTS.md: rules for AI coding agents and humans

The single source of rules for this repo. `CLAUDE.md` only imports this file.
The rules are the same for people and agents. Each rule names the check that enforces it.

## 1. What this system is

PatchGate is a harness around a coding agent: context, tools, permissions, sandbox, gates,
evals and an audit trail. The harness is Python (`src/patchgate/`). The code its agent works
on is a small .NET 10 service, `DocumentVault` (`target/`). All data is synthetic.

## 2. Commands

| Command | What it does |
|---|---|
| `make setup` | Install from lockfiles (uv, NuGet) |
| `make lint` | ruff, mypy --strict, import-linter, dotnet format, build with warnings as errors, viewer typecheck, ESLint and data schema |
| `make test-unit` | Python and .NET unit tests |
| `make test-integration` | Integration tests (real Docker, real git) and combined coverage (>= 85% per language) |
| `make test-e2e` | Full Spec to PR runs through the CLI, sandbox and git, with a fake `gh` |
| `make demo` | Offline Spec to PR demo, scripted provider, no API key |
| `make evals` | Scripted eval suite (20 cases) against `evals/thresholds.json` |
| `make evals-record` | Rerun the evals and write `evals/results.json`; then `make readme-numbers` |
| `make security` | gitleaks, pip-audit, NuGet vulnerabilities, actionlint, zizmor, Trivy |
| `make test-viewer` | Playwright on the built viewer: axe in light and dark mode, CSP, keyboard, mobile |
| `make docs-check` | LICENSE is MIT, relative Markdown links resolve, README numbers match `evals/results.json` |
| `make check` | All of the above. Run before every PR |

## 3. Architecture boundaries

- `patchgate.domain` is pure Python: no I/O, no imports from other `patchgate` packages.
  Enforced by import-linter (`pyproject.toml`, `[tool.importlinter]`).
- `patchgate.cli` is the composition root. Nothing imports it. Enforced by import-linter.
- In `target/`, endpoints decide access only through `AccessPolicy`. A caller who cannot
  read a document gets 404, never 403. Enforced by `DocumentApiTests`.

## 4. Conventions

- Python 3.12, type hints everywhere, `mypy --strict` and ruff clean. Enforced by `make lint`.
- C#: nullable enabled, warnings are errors, `latest-recommended` analyzers, file-scoped
  namespaces. Enforced by `target/Directory.Build.props` and `dotnet format`.
- Package versions live in `uv.lock` and `target/Directory.Packages.props` with NuGet lock
  files. Restore runs in locked mode. Enforced by `make setup` in CI.
- Comments explain why, not what.
- Conventional commits (`feat(policy): ...`). A new dependency is justified in its commit message.

## 5. Tests

- Every behaviour change ships with a test that fails without the change.
- Every guardrail and gate gets a negative test: prove the forbidden thing is blocked.
- Python unit tests (`tests/unit`) do no I/O beyond `tmp_path`. Integration tests
  (`tests/integration`) may use Docker, git and the file system.
- Line coverage of unit + integration tests is at least 85%, separately for Python and .NET.
  Enforced by `make test-integration`.

## 6. Security rules

- No secrets in code, fixtures, logs or commits. `.env` is git-ignored; `.env.example` has
  names only.
- All data in `target/` and `specs/` is synthetic. No real company names, products or people.
- SQL in `target/` uses parameters only. No string-built SQL.

## 7. Never do

1. Disable, skip, delete or weaken a test, threshold or CI check to get a green build.
2. Edit `.github/workflows/`, `AGENTS.md`, `CLAUDE.md`, lockfiles or project files without
   the owner asking for it.
3. Merge a PR or push to `main`.
4. Commit secrets or `.env` files.
5. Use real personal or company data, even in tests.
6. Claim in docs something that is not implemented and tested.

## 8. Definition of done

- `make check` passes locally and the `gate` check is green.
- New behaviour has tests; guardrails have negative tests.
- Docs and ADRs are updated if a decision changed.
- The PR template is filled in, including the AI assistance section.

## 9. If a rule blocks you

Stop and ask. Do not work around it.
