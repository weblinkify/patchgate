# ADR 0006: Static viewer instead of a hosted agent

Status: accepted, 2026-12-23

## Context

People should be able to see what a run looks like without installing anything. Running the agent
on a public site would mean running untrusted code, holding a model key and paying for every
visitor.

## Decision

`web/` is a static, read-only site that replays recorded runs exported by `patchgate export`. The
data is secret-scanned before it is committed. Every page says "Recorded run". There is no backend,
API key or environment secret. Vercel builds it from Git; no Vercel token is stored in GitHub.

## Consequences

- Nothing on the site is live, and it must never look live.
- Strict Content Security Policy is possible (no inline code, no `eval`), and it is tested.
- Showing a new run means exporting and committing it.
