"""Command allow-list. There is no shell tool: each command is a fixed argv built from typed,
validated arguments, and run without a shell."""

from __future__ import annotations

import re
from collections.abc import Callable, Mapping

SOLUTION = "target/DocumentVault.slnx"
# The sandbox image bakes every NuGet package here; restore never needs the network.
OFFLINE_FEED = "/opt/nuget/packages"
RESULTS_DIR = ".patchgate-results"

_FILTER = re.compile(r"^[A-Za-z0-9_.~=!&|()\-, ]{1,200}$")


class CommandError(ValueError):
    pass


def _restore_args() -> list[str]:
    return [f"-p:RestoreSources={OFFLINE_FEED}", "-p:RestoreLockedMode=true", "--nologo"]


def _dotnet_test(args: Mapping[str, object]) -> list[str]:
    argv = ["dotnet", "test", SOLUTION, *_restore_args()]
    argv += ["--logger", "trx;LogFilePrefix=results", "--results-directory", RESULTS_DIR]
    if args.get("coverage"):
        argv += ["--collect", "Code Coverage;Format=cobertura"]
    test_filter = args.get("filter")
    if test_filter is not None:
        if not isinstance(test_filter, str) or not _FILTER.match(test_filter):
            raise CommandError("filter has characters that are not allowed")
        argv += ["--filter", test_filter]
    return argv


def _dotnet_build(_args: Mapping[str, object]) -> list[str]:
    return ["dotnet", "build", SOLUTION, *_restore_args(), "-warnaserror"]


_COMMANDS: dict[str, tuple[frozenset[str], Callable[[Mapping[str, object]], list[str]]]] = {
    "dotnet_test": (frozenset({"filter", "coverage"}), _dotnet_test),
    "dotnet_build": (frozenset(), _dotnet_build),
}


def build_command(name: str, args: Mapping[str, object]) -> list[str]:
    if name not in _COMMANDS:
        raise CommandError(f"command {name!r} is not allowed")
    known, builder = _COMMANDS[name]
    unknown = sorted(set(args) - known)
    if unknown:
        raise CommandError(f"unknown argument(s) for {name}: {', '.join(unknown)}")
    return builder(args)
