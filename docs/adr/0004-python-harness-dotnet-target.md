# ADR 0004: Python harness, .NET target

Status: accepted, 2026-12-23

## Context

The harness is orchestration: files, git, Docker, JSON, HTTP. The code the agent changes should be a
typed, compiled service with real tests, so the gates have something meaningful to judge.

## Decision

The harness is Python 3.12 with strict typing (`mypy --strict`, Pydantic). The target,
`DocumentVault`, is a small .NET 10 minimal API with SQLite and xUnit. The harness never imports
.NET code; it only reads build output, TRX test results and Cobertura coverage, through a small
adapter (`src/patchgate/dotnet/`).

## Consequences

- Two toolchains to install (uv and the .NET SDK); `make setup` does both from lockfiles.
- The boundary is files, so a different target language would need a new adapter, not a new harness.
- Compiler errors give the fail-first gate a precise signal (missing-feature error codes).
