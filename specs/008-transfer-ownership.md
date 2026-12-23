# Spec 008: Transfer ownership

People change teams. An owner must be able to hand a document to someone else.

## Acceptance criteria

- **AC-001**: The owner can transfer a document with `PUT /documents/{id}/owner` and body `{ "userId": "..." }` (200). The new owner can then manage grants.
- **AC-002**: After the transfer the previous owner has no access (404) unless a grant is added later. Any grant the new owner had is removed.
- **AC-003**: Grantees get 403, users without access get 404, and a blank or over-long user id (more than 64 characters) or the current owner gets 400.

## Allowed paths

- `target/src/DocumentVault/**`
- `target/tests/**`
