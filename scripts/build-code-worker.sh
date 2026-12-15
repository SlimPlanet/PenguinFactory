#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
uv sync --locked --group embeddings --group code --group verifier
if [[ "${1:-native}" == native ]]; then
  ./scripts/install-copilot-runtime.sh
else
  ./scripts/install-copilot-runtime.sh fetch "$(docker info --format '{{.Architecture}}')"
fi

work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
cp deploy/code/verify.py "$work/"
cp pyproject.toml uv.lock "$work/"
if [[ -n "${PENGUIN__DELIVERY__CONTAINER_HOST:-}" ]]; then
  export DOCKER_HOST="$PENGUIN__DELIVERY__CONTAINER_HOST"
fi
"${PENGUIN__DELIVERY__CONTAINER_COMMAND:-docker}" build \
  -f deploy/code/Dockerfile.verifier -t penguin-calculator-verifier:local "$work"
