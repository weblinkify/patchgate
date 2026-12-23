# Spec 004: Delete a document

Owners need to remove documents they no longer want to keep.

## Acceptance criteria

- **AC-001**: The owner can delete a document with `DELETE /documents/{id}` (204). Afterwards everyone, the owner included, gets 404 for it.
- **AC-002**: Deleting removes the document's versions and grants, so grantees lose access and it leaves their lists.
- **AC-003**: A grantee, even with Write, gets 403; a user without access gets 404.

## Allowed paths

- `target/src/DocumentVault/**`
- `target/tests/**`
