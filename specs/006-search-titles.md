# Spec 006: Search documents by title

Users with many documents need to find one by its title.

## Acceptance criteria

- **AC-001**: `GET /documents?q=text` returns only documents whose title contains the text, ignoring case.
- **AC-002**: Search never returns a document the caller cannot read.
- **AC-003**: A missing or blank `q` returns every document the caller can read, as before.

## Allowed paths

- `target/src/DocumentVault/**`
- `target/tests/**`
