# Spec 007: Restore an old version

Writers sometimes need to go back to an earlier version. Restoring must keep history: it adds a new version.

## Acceptance criteria

- **AC-001**: `POST /documents/{id}/versions/{n}/restore` creates a new latest version with the content of version n, authored by the caller, and returns 201.
- **AC-002**: Earlier versions are unchanged after a restore.
- **AC-003**: Restoring a version that does not exist returns 404. Readers get 403 and users without access get 404.

## Allowed paths

- `target/src/DocumentVault/**`
- `target/tests/**`
