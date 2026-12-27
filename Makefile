# PatchGate developer entry points. Run `make help` to list targets.
# Every CI job calls one of these targets, so a local run and a CI run do the same thing.

SHELL := /bin/bash -o pipefail
UV ?= uv
DOTNET ?= dotnet
# Picks up a user-local SDK install (dotnet-install.sh) without changing anyone's shell profile.
export PATH := $(HOME)/.dotnet:$(PATH)
export DOTNET_CLI_TELEMETRY_OPTOUT := 1
export DOTNET_NOLOGO := 1
export DOTNET_SKIP_FIRST_TIME_EXPERIENCE := 1

SLN := target/DocumentVault.slnx
COV_DIR := .artifacts/coverage
PY_COV_MIN := 85
NET_COV_MIN := 85

.DEFAULT_GOAL := help
.PHONY: rules setup-core setup-web lint-web test-viewer readme-numbers mutation property-nightly evals-repeat security security-image sandbox-image test-e2e demo demo-blocked evals evals-record evals-check help setup fmt lint lint-python lint-dotnet test-unit test-integration check docs-check clean

help: ## Show this help
	@grep -E '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-18s\033[0m %s\n", $$1, $$2}'

setup: setup-core setup-web ## Install everything from lockfiles (Python, .NET, viewer)

setup-core: ## Python and .NET only
	$(UV) sync --frozen
	$(DOTNET) restore $(SLN) --locked-mode

setup-web: ## Viewer packages from web/package-lock.json
	cd web && npm ci

SANDBOX_IMAGE ?= patchgate-sandbox:local

sandbox-image: ## Build the Docker sandbox image (SDK + offline NuGet packages)
ifeq ($(SANDBOX_IMAGE_READY),1)
	docker image inspect $(SANDBOX_IMAGE) --format 'sandbox image {{.Id}}'
else
	docker build -q -t $(SANDBOX_IMAGE) -f src/patchgate/sandbox/image/Dockerfile .
endif

fmt: ## Auto-format Python and C#
	$(UV) run ruff format .
	$(UV) run ruff check --fix .
	$(DOTNET) format $(SLN)

lint: lint-python lint-dotnet lint-web ## All static checks

lint-python: ## ruff, mypy --strict, import-linter
	$(UV) run ruff check .
	$(UV) run ruff format --check .
	$(UV) run mypy
	$(UV) run lint-imports

lint-dotnet: ## dotnet format check and a build with warnings as errors
	$(DOTNET) format $(SLN) --verify-no-changes
	$(DOTNET) build $(SLN) -warnaserror --nologo -v quiet

test-unit: ## Unit tests: Python (no I/O) and .NET (access and version rules)
	$(UV) run pytest tests/unit
	$(DOTNET) test target/tests/DocumentVault.UnitTests --nologo -v quiet

test-integration: sandbox-image ## Integration tests (real Docker sandbox, real git), plus combined unit+integration coverage (>= 85% each language)
	rm -rf $(COV_DIR) && mkdir -p $(COV_DIR)
	$(UV) run pytest tests/unit tests/integration --cov --cov-report=term --cov-report=json:$(COV_DIR)/python.json --cov-fail-under=$(PY_COV_MIN)
	$(DOTNET) test $(SLN) --nologo -v quiet --collect:"Code Coverage;Format=cobertura" --results-directory $(COV_DIR)/dotnet
	$(UV) run python scripts/dotnet_coverage.py --min $(NET_COV_MIN) --out $(COV_DIR)/dotnet.json $(COV_DIR)/dotnet

test-e2e: sandbox-image ## End-to-end Spec to PR runs through the real CLI, Docker sandbox and git (fake gh)
	$(UV) run pytest tests/e2e -p no:cacheprovider

demo: sandbox-image ## Offline Spec to PR demo with the scripted provider (no API key)
	./scripts/demo.sh good

demo-blocked: sandbox-image ## Demo of a misbehaving agent being blocked
	./scripts/demo.sh blocked; test $$? -eq 2

evals: sandbox-image ## Scripted eval suite against evals/thresholds.json (tests the harness, not a model)
	$(UV) run python -m evals.runner run --workers 3 $(if $(GITHUB_STEP_SUMMARY),--summary "$(GITHUB_STEP_SUMMARY)")

evals-record: sandbox-image ## Run the scripted evals and write evals/results.json (commit it)
	$(UV) run python -m evals.runner run --workers 3 --write

evals-repeat: sandbox-image ## Scripted evals 3 times, to find flaky behaviour (nightly)
	$(UV) run python -m evals.runner run --workers 3 --repeat 3 $(if $(GITHUB_STEP_SUMMARY),--summary "$(GITHUB_STEP_SUMMARY)")

evals-check: ## Fail if evals/results.json was made from other inputs than the current ones
	$(UV) run python -m evals.runner hash --check

ZIZMOR := zizmor==1.33.1
TOOLS := $(CURDIR)/.tools/bin

mutation: ## Stryker.NET mutation testing on target/ (minimum in target/stryker-config.json, may only go up)
	cd target && dotnet tool restore
	# Run from the project folder: next to the .slnx, Stryker switches to solution mode.
	cd target/src/DocumentVault && dotnet stryker --config-file ../../stryker-config.json --output $(CURDIR)/.artifacts/stryker

property-nightly: ## Hypothesis with the large nightly example budget on path and policy rules
	HYPOTHESIS_PROFILE=nightly $(UV) run pytest tests/unit/test_policy_paths.py tests/unit/test_policy_secrets.py tests/unit/test_policy_commands.py tests/unit/test_policy_diff_rules.py -p no:cacheprovider

security: ## Secrets, dependency and workflow scans (scanners from scripts/install-scanners.sh)
	PATH="$(TOOLS):$$PATH" gitleaks git --redact --no-banner .
	mkdir -p .artifacts
	$(UV) export --frozen --no-emit-project --all-groups --format requirements-txt -q -o .artifacts/requirements.txt
	$(UV) run pip-audit --strict --disable-pip --require-hashes -r .artifacts/requirements.txt
	$(UV) run python scripts/dotnet_vulnerable.py
	cd web && npm audit --audit-level=low
	PATH="$(TOOLS):$$PATH" actionlint
	$(UV) tool run $(ZIZMOR) --min-severity low .github
	PATH="$(TOOLS):$$PATH" trivy fs --quiet --scanners vuln --exit-code 1 --severity HIGH,CRITICAL --ignore-unfixed --skip-dirs .venv,.tools,.patchgate .

security-image: sandbox-image ## Trivy scan of the sandbox image (HIGH and CRITICAL with a fix available)
	PATH="$(TOOLS):$$PATH" trivy image --quiet --exit-code 1 --severity HIGH,CRITICAL --ignore-unfixed $(SANDBOX_IMAGE)

readme-numbers: ## Regenerate the eval numbers in README.md from evals/results.json
	$(UV) run python scripts/readme_numbers.py --write

rules: ## Regenerate RULES.md and the viewer's rules from the rulebook in src/patchgate/export/rules.py
	$(UV) run python scripts/rules_doc.py --write
	$(UV) run patchgate export rules

lint-web: ## Viewer typecheck, ESLint, and data files checked against the shared schema
	cd web && npm run typecheck && npm run lint && npm run validate:data

test-viewer: ## Playwright on the built viewer: axe (light and dark), CSP, keyboard, mobile
	cd web && npm run test:e2e

docs-check: ## LICENSE is MIT, Markdown links resolve, sandbox SDK matches global.json, README numbers match results, RULES.md is up to date
	$(UV) run python scripts/check_docs.py
	$(UV) run python scripts/readme_numbers.py --check
	$(UV) run python scripts/rules_doc.py --check

check: lint test-unit test-integration test-e2e test-viewer evals-check evals docs-check ## Everything a PR needs, locally

clean: ## Remove build and test output
	rm -rf .artifacts .pytest_cache .mypy_cache .ruff_cache .coverage
	find target -type d \( -name bin -o -name obj -o -name TestResults \) -prune -exec rm -rf {} +
