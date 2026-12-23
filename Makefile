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
.PHONY: sandbox-image test-e2e demo demo-blocked help setup fmt lint lint-python lint-dotnet test-unit test-integration check docs-check clean

help: ## Show this help
	@grep -E '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-18s\033[0m %s\n", $$1, $$2}'

setup: ## Install everything from lockfiles (Python, .NET)
	$(UV) sync --frozen
	$(DOTNET) restore $(SLN) --locked-mode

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

lint: lint-python lint-dotnet ## All static checks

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
	$(DOTNET) test $(SLN) --nologo -v quiet --collect:"XPlat Code Coverage" --results-directory $(COV_DIR)/dotnet
	$(UV) run python scripts/dotnet_coverage.py --min $(NET_COV_MIN) --out $(COV_DIR)/dotnet.json $(COV_DIR)/dotnet

test-e2e: sandbox-image ## End-to-end Spec to PR runs through the real CLI, Docker sandbox and git (fake gh)
	$(UV) run pytest tests/e2e -p no:cacheprovider

demo: sandbox-image ## Offline Spec to PR demo with the scripted provider (no API key)
	./scripts/demo.sh good

demo-blocked: sandbox-image ## Demo of a misbehaving agent being blocked
	./scripts/demo.sh blocked; test $$? -eq 2

docs-check: ## LICENSE is MIT, Markdown links resolve, sandbox SDK matches global.json
	$(UV) run python scripts/check_docs.py

check: lint test-unit test-integration docs-check ## Everything a PR needs, locally

clean: ## Remove build and test output
	rm -rf .artifacts .pytest_cache .mypy_cache .ruff_cache .coverage
	find target -type d \( -name bin -o -name obj -o -name TestResults \) -prune -exec rm -rf {} +
