# PatchGate sandbox image: the .NET SDK pinned to the version in target/global.json, plus every
# NuGet package the target needs, so restore works with --network none.
# `make docs-check` fails if this SDK version and target/global.json differ.
FROM mcr.microsoft.com/dotnet/sdk:11.0.101@sha256:d50f6bd1a60bcc7a16eb0ea542e5663a7ddba5308a35f106c53e5c4465873831

ENV DOTNET_CLI_TELEMETRY_OPTOUT=1 \
    DOTNET_NOLOGO=1 \
    DOTNET_SKIP_FIRST_TIME_EXPERIENCE=1 \
    DOTNET_GENERATE_ASPNET_CERTIFICATE=false

# Restore the target once, with network, at build time. The packages folder doubles as the
# offline feed (-p:RestoreSources) and the read-only fallback folder at run time.
WORKDIR /seed
COPY target/global.json target/nuget.config target/Directory.Build.props target/Directory.Packages.props target/DocumentVault.slnx ./
COPY target/src/DocumentVault/DocumentVault.csproj target/src/DocumentVault/packages.lock.json src/DocumentVault/
COPY target/tests/DocumentVault.UnitTests/DocumentVault.UnitTests.csproj target/tests/DocumentVault.UnitTests/packages.lock.json tests/DocumentVault.UnitTests/
COPY target/tests/DocumentVault.IntegrationTests/DocumentVault.IntegrationTests.csproj target/tests/DocumentVault.IntegrationTests/packages.lock.json tests/DocumentVault.IntegrationTests/
RUN NUGET_PACKAGES=/opt/nuget/packages dotnet restore DocumentVault.slnx --locked-mode \
    && chmod -R a+rX /opt/nuget \
    && rm -rf /seed /root/.nuget /tmp/*

# dotnet-user-jwts bundles a vulnerable Microsoft.Bcl.Cryptography (CVE-2026-128145) and the sandbox
# never uses it; deleting it is smaller than waiting for a patched SDK image.
RUN rm -rf /usr/share/dotnet/sdk/*/DotnetTools/dotnet-user-jwts

RUN useradd --uid 10001 --user-group --no-create-home --home-dir /home/sandbox sandbox

USER 10001:10001
WORKDIR /work
