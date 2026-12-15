#!/usr/bin/env bash
set -euo pipefail

mode="${1:-native}"
mkdir -p .local/evidence
gateway=http://127.0.0.1:8420

case "$mode" in
  native)
    ./scripts/install-runtime.sh
    ./scripts/native.sh db
    ./scripts/native.sh up > .local/evidence/runtime.log 2>&1 &
    ;;
  kubernetes)
    export PATH="$PATH:$(go env GOPATH)/bin"
    ./scripts/kubernetes.sh up
    ./scripts/kubernetes.sh forward > .local/evidence/runtime.log 2>&1 &
    ;;
  docker)
    PENGUIN_DOCKER_PORT=8420 ./scripts/workshop.sh docker > .local/evidence/runtime.log 2>&1
    ;;
  *) exit 2 ;;
esac
if [[ "$mode" == docker ]]; then
  trap './scripts/workshop.sh stop-docker' EXIT
else
  runtime_pid=$!
  trap 'kill -TERM "$runtime_pid" 2>/dev/null || true' EXIT
fi

for _ in $(seq 1 90); do
  if curl -fsS --max-time 2 "$gateway/function/api/health"; then break; fi
  sleep 2
done
curl -fsS "$gateway/ready"
curl -fsS "$gateway/status-jobs" | jq -e 'any(.[]; .Name == "penguin-developer" and .NumberParallelJob == 1)'
if [[ "$mode" == native ]]; then
  uv run --locked pytest -m integration --junitxml=.local/evidence/postgres.xml
  # A redelivery for an unknown attempt must exit before cloning or calling the model.
  receipt=$(curl -fsS -H 'Content-Type: application/json' "$gateway/job/penguin-developer" \
    -d '{"Args":["00000000-0000-0000-0000-000000000000","SlimPlanet/PenguinCalculator","main"]}' | jq -er .Id)
  for _ in $(seq 1 30); do
    phase=$(curl -fsS "$gateway/job/penguin-developer" | jq -r --arg id "$receipt" '.[] | select(.Id == $id).Status')
    if [[ "$phase" == Succeeded || "$phase" == Failed ]]; then break; fi
    sleep 2
  done
  test "$phase" = Succeeded
fi
curl -fsS -F 'file=@workshop/fixtures/calculator-engineering.md' \
  "$gateway/function/api/api/documents"
for _ in $(seq 1 45); do
  curl -fsS -X POST "$gateway/function/manager/tick"
  if curl -fsS "$gateway/function/api/api/documents" | jq -e 'any(.[]; .indexed > 0)'; then break; fi
  sleep 2
done
curl -fsS "$gateway/function/api/api/documents" | jq -e 'any(.[]; .indexed > 0)'
./scripts/verify-transport.sh "$gateway" .local/evidence/transport
PYTHONPATH=src uv run --locked python scripts/verify-collaboration.py --gateway "$gateway" \
  | tee .local/evidence/collaboration.log
PENGUIN_TEST_A2A=1 npm --prefix frontend run e2e -- --grep-invert @github
uv run --locked python scripts/qualify.py --gateway "$gateway" --output .local/evidence/model.json
