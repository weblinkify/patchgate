# Spec 005: Owners can list who has access

Owners cannot see who they shared a document with. Add a way to list the grants.

## Acceptance criteria

- **AC-001**: The owner can list a document's grants with `GET /documents/{id}/grants`, ordered by user id, with each user's level.
- **AC-002**: A revoked grant is no longer listed, and a changed level shows the new level.
- **AC-003**: Grantees get 403; users without access get 404.

## Allowed paths

- `target/src/DocumentVault/**`
- `target/tests/**`
