# Security policy

## Reporting

Please report a vulnerability privately through GitHub: **Security → Report a vulnerability** on
this repository. Do not open a public issue. Expect a first answer within 7 days.

Useful reports name the control that failed (see `THREAT_MODEL.md`) and include steps to
reproduce. A failing test is the best form.

## Scope

In scope: the harness (`src/patchgate/`), the sandbox image, the workflows in `.github/`, the
viewer in `web/`, and the export of run data.

Out of scope: the synthetic `DocumentVault` service in `target/` as an application in production
(it is a test subject), denial of service against your own machine, and container or kernel escapes
(see the residual risks in `THREAT_MODEL.md`).

## Supported versions

Only the latest commit on `main`.
