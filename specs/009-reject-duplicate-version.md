# Spec 009: Do not store unchanged versions

Clients sometimes save without changes, which fills the history with copies.

## Acceptance criteria

- **AC-001**: Adding a version whose content is exactly the same as the latest version returns 409 and creates no version.
- **AC-002**: Content that differs, even only in whitespace or case, is stored as a new version as before.

## Allowed paths

- `target/src/DocumentVault/**`
- `target/tests/**`
