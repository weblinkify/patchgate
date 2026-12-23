# Spec 002: Rename a document

Titles change as work moves on. Writers should be able to rename a document without creating a new one.

## Acceptance criteria

- **AC-001**: The owner and users with a Write grant can rename a document with `PUT /documents/{id}/title`; later reads show the new title.
- **AC-002**: A blank title or one longer than 200 characters is rejected with 400 and the title stays the same.
- **AC-003**: A user with only a Read grant gets 403; a user without access gets 404.

## Allowed paths

- `target/src/DocumentVault/**`
- `target/tests/**`
