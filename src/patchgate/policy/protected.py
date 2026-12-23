"""Files the agent may never change, whatever the spec allows.

CI config, the rules, the thresholds, the harness and its gates, project files and lockfiles.
If an agent could edit these, it could switch off the checks that judge it.
"""

from __future__ import annotations

PROTECTED: tuple[str, ...] = (
    ".github/**",
    ".git/**",
    "AGENTS.md",
    "CLAUDE.md",
    "Makefile",
    "pyproject.toml",
    "uv.lock",
    "src/patchgate/**",
    "evals/**",
    "scripts/**",
    "web/package.json",
    "web/package-lock.json",
    "**/thresholds.json",
    "**/*.csproj",
    "**/*.sln",
    "**/*.slnx",
    "**/Directory.Build.props",
    "**/Directory.Build.targets",
    "**/Directory.Packages.props",
    "**/global.json",
    "**/nuget.config",
    "**/NuGet.Config",
    "**/packages.lock.json",
    "**/.editorconfig",
    "**/*.runsettings",
    "**/stryker-config.json",
)

# Where tests live in the target. Existing files here, helpers and fixtures included, are read-only.
TEST_GLOBS: tuple[str, ...] = ("target/tests/**",)
