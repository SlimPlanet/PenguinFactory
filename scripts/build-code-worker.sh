#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
docker build -f deploy/code/Dockerfile.copilot -t penguin-copilot:local deploy/code
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
cp deploy/code/verify.py "$work/"
cp pyproject.toml uv.lock "$work/"
docker build -f deploy/code/Dockerfile.verifier -t penguin-calculator-verifier:local "$work"
