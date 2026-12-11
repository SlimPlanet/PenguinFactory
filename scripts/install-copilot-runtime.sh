#!/usr/bin/env bash
set -euo pipefail

root=$(cd -- "$(dirname -- "$0")/.." && pwd)
cd "$root"
version=1.0.124
platform=$(.venv/bin/python -c 'from copilot._cli_download import get_runtime_platform; print(get_runtime_platform())')
base=https://github.com/github/copilot-cli/releases/download/v"$version"
name="github-copilot-$version-$platform.tgz"
mkdir -p .local
if test -x .local/copilot-runtime/copilot-runtime && test -s .local/copilot-runtime/runtime.node; then
  exit 0
fi
stage=$(mktemp -d "$root/.local/copilot-provision.XXXXXXXX")
trap 'rm -rf -- "$stage"' EXIT
curl -fsSL --retry 2 "$base/SHA256SUMS.txt" -o "$stage/SHA256SUMS.txt"
curl -fsSL --retry 2 "$base/$name" -o "$stage/$name"
(
  cd "$stage"
  awk -v file="$name" '$2 == file || $2 == "*" file { print }' SHA256SUMS.txt > package.sha256
  test -s package.sha256
  shasum -a 256 -c package.sha256
)
.venv/bin/python - "$stage/$name" "$stage/runtime" <<'PY'
import sys
from pathlib import Path
from copilot._cli_download import _materialize_runtime_bundle, get_runtime_platform
_materialize_runtime_bundle(Path(sys.argv[1]).read_bytes(), get_runtime_platform(), Path(sys.argv[2]))
PY
test ! -e .local/copilot-runtime
mv "$stage/runtime" .local/copilot-runtime
