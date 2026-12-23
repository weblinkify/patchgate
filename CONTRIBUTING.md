# Contributing

The rules for people and AI agents are the same and live in [AGENTS.md](AGENTS.md). Read it first.

## Setup

You need Python 3.12 with [uv](https://docs.astral.sh/uv/), the .NET 10 SDK, Docker and Node 22.

```bash
make setup     # install from lockfiles
make demo      # offline Spec to PR run, no API key
make check     # everything CI runs, before every PR
```

## Making a change

1. Branch from `main`. Never push to `main`.
2. For a guardrail or gate, write the negative test first and see it fail.
3. Keep the change small and in one concern. Use conventional commits (`fix(policy): ...`).
4. A new dependency is justified in its commit message.
5. If a decision changes, update the ADR in `docs/adr/` or add one.
6. Open a PR and fill in the template, including the AI assistance section.

The `gate` check must be green. Never weaken a test, threshold or check to get there; if a rule
blocks you, stop and ask.

## Eval results

If you change anything under `src/`, `target/`, `specs/` or `evals/`, the recorded results go out
of date and CI fails `make evals-check`. Run `make evals-record`, then `make readme-numbers`, and
commit `evals/results.json` and `README.md`.
