# Spec 003: List a document's versions

Readers need to see the history of a document before they open an old version.

## Acceptance criteria

- **AC-001**: `GET /documents/{id}/versions` returns every version in ascending order with its number, author and creation time, but not its content.
- **AC-002**: Users with any grant can list versions; a user without access gets 404.

## Allowed paths

- `target/src/DocumentVault/**`
- `target/tests/**`
