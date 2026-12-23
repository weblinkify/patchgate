# Spec 001: Grants can expire

Owners share documents with contractors for a fixed period. Today a grant lasts until the
owner remembers to revoke it. Let the owner set an expiry time when granting access.

## Acceptance criteria

- **AC-001**: After a grant's expiry time has passed, the grantee can no longer read the document and gets 404.
- **AC-002**: Before its expiry time, a grant gives the same access as a grant without expiry.
- **AC-003**: Granting with an expiry time that is not in the future is rejected with 400.
- **AC-004**: A grant without an expiry time never expires.

## Allowed paths

- `target/src/DocumentVault/**`
- `target/tests/**`

## Notes

- Use the injected `TimeProvider` for "now", so tests can control time.
- Existing tests must keep passing unchanged.
