# Spec 010: Show only my own documents

The list mixes documents shared with a user and documents they own.

## Acceptance criteria

- **AC-001**: `GET /documents?owned=true` returns only documents the caller owns.
- **AC-002**: Without the parameter, or with `owned=false`, the list is unchanged: owned and shared documents.

## Allowed paths

- `target/src/DocumentVault/**`
- `target/tests/**`
