# ADR 0002: Docker sandbox for every build and test

Status: accepted, 2026-12-23

## Context

The agent writes C# that is then compiled and run. Running that code on the host would give it the
host's files, network and credentials.

## Decision

All `dotnet build` and `dotnet test` runs happen in a fresh container
(`src/patchgate/sandbox/runner.py`): no network, read-only root, non-root user 10001, all
capabilities dropped, `no-new-privileges`, CPU, memory, process and time limits, and size-limited
`/tmp` and home. Only a throwaway copy of the workspace is mounted. The environment is explicit;
nothing is forwarded from the host. NuGet packages are baked into the image, so restore works
offline. The Docker socket is never mounted. The image is built in CI and never pushed.

## Consequences

- Each property has a test against real Docker (`tests/integration/test_sandbox.py`).
- The harness needs Docker, so it cannot run on a static host (see ADR 0006).
- Test code and product code share one container, so a test could write a fake result file. The
  gates also require the runner's exit code. See `THREAT_MODEL.md`.
- A container is not a VM. A kernel escape is out of scope.
