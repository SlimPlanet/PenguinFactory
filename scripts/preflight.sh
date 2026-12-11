#!/usr/bin/env bash
set -euo pipefail
for command in uv node npm git gh jq curl unzip shasum docker; do
  command -v "$command" >/dev/null || { printf 'Missing %s\n' "$command" >&2; exit 1; }
done
uv run --no-project --python 3.14 python --version
node --version
docker info --format '{{.ServerVersion}}'
for command in kubectl kind; do command -v "$command" || true; done
df -h .
