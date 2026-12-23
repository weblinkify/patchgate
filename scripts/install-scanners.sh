#!/usr/bin/env bash
# Install pinned security scanners into .tools/bin (Linux x86_64, as on CI).
# Each download is checked against a SHA-256 committed here, so a changed release asset fails the job.
set -euo pipefail

dest="${1:-.tools/bin}"
mkdir -p "$dest"
case "$(uname -s)-$(uname -m)" in
  Linux-x86_64) ;;
  *) echo "install-scanners: only Linux x86_64 is scripted; install gitleaks, actionlint and trivy yourself" >&2; exit 1 ;;
esac

fetch() { # name url sha256
  local name="$1" url="$2" sum="$3" tmp
  tmp="$(mktemp -d)"
  curl -fsSL --retry 3 -o "$tmp/pkg.tar.gz" "$url"
  echo "$sum  $tmp/pkg.tar.gz" | sha256sum --check --quiet
  tar -xzf "$tmp/pkg.tar.gz" -C "$tmp" "$name"
  install -m 0755 "$tmp/$name" "$dest/$name"
  rm -rf "$tmp"
}

fetch gitleaks https://github.com/gitleaks/gitleaks/releases/download/v8.30.1/gitleaks_8.30.1_linux_x64.tar.gz \
  551f6fc83ea457d62a0d98237cbad105af8d557003051f41f3e7ca7b3f2470eb
fetch actionlint https://github.com/rhysd/actionlint/releases/download/v1.7.12/actionlint_1.7.12_linux_amd64.tar.gz \
  8aca8db96f1b94770f1b0d72b6dddcb1ebb8123cb3712530b08cc387b349a3d8
fetch trivy https://github.com/aquasecurity/trivy/releases/download/v0.77.0/trivy_0.77.0_Linux-64bit.tar.gz \
  c9504e6ff8184b91e8e7266c84ad8538f76347f1e5488e07cb083855883cd9a6
echo "scanners installed in $dest"
