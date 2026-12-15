#!/usr/bin/env bash
set -euo pipefail

root=$(cd -- "$(dirname -- "$0")/.." && pwd)
cd "$root"
version=$(.venv/bin/python -c 'from copilot._cli_version import CLI_VERSION; print(CLI_VERSION)')
[[ "$version" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]]
platform=$(.venv/bin/python -c 'from copilot._cli_download import get_runtime_platform; print(get_runtime_platform())')
if [[ "${1:-}" == fetch ]]; then
  case "$2" in
    x86_64|amd64) platform=linux-x64 ;;
    aarch64|arm64) platform=linux-arm64 ;;
    *) exit 2 ;;
  esac
fi
base=https://github.com/github/copilot-cli/releases/download/v"$version"
name="github-copilot-$version-$platform.tgz"
mkdir -p .local
target=".local/copilot-$version-$platform"
if [[ "${1:-}" != fetch && -x "$target/copilot-runtime" && -s "$target/runtime.node" ]]; then
  printf '%s\n' "$target/copilot-runtime" > .local/copilot-current
  exit 0
fi
stage=$(mktemp -d "$root/.local/copilot-provision.XXXXXXXX")
trap 'rm -rf -- "$stage"' EXIT
if [[ -f models/runtime/$name && -f models/runtime/$name.sha256 ]]; then
  cp "models/runtime/$name" "$stage/$name"
  cp "models/runtime/$name.sha256" "$stage/SHA256SUMS.txt"
else
  curl -fsSL --retry 2 "$base/SHA256SUMS.txt" -o "$stage/SHA256SUMS.txt"
  curl -fsSL --retry 2 "$base/$name" -o "$stage/$name"
fi
(
  cd "$stage"
  awk -v file="$name" '$2 == file || $2 == "*" file { print }' SHA256SUMS.txt > package.sha256
  test -s package.sha256
  shasum -a 256 -c package.sha256
)
if [[ "${1:-}" == fetch ]]; then
  mkdir -p models/runtime
  mv "$stage/$name" "models/runtime/$name"
  mv "$stage/package.sha256" "models/runtime/$name.sha256"
  exit 0
fi
.venv/bin/python - "$stage/$name" "$stage/runtime" <<'PY'
import sys
from pathlib import Path
from copilot._cli_download import _materialize_runtime_bundle, get_runtime_platform
_materialize_runtime_bundle(Path(sys.argv[1]).read_bytes(), get_runtime_platform(), Path(sys.argv[2]))
PY
mv "$stage/runtime" "$target"
printf '%s\n' "$target/copilot-runtime" > .local/copilot-current
