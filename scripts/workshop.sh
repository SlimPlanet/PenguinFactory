#!/usr/bin/env bash
set -euo pipefail

cd -- "$(dirname -- "$0")/.."

require() {
  for dependency in "$@"; do
    if ! command -v "$dependency" >/dev/null; then
      printf 'Missing prerequisite: %s\n' "$dependency" >&2
      exit 1
    fi
  done
}

docker_compose() {
  if docker compose version >/dev/null 2>&1; then
    docker compose -f deploy/docker/compose.yaml "$@"
  else
    require docker-compose
    docker-compose -f deploy/docker/compose.yaml "$@"
  fi
}

stop_docker() {
  docker_compose stop slimfaas
  local containers
  containers=$(docker ps -aq --filter 'label=SlimFaas/Namespace=penguin-factory-docker')
  if [[ -n "$containers" ]]; then
    while IFS= read -r container; do docker rm -f "$container" >/dev/null; done <<< "$containers"
  fi
  docker_compose down
}

case "${1:-}" in
  native) require node npm unzip ;;
  kind) require kind kubectl ;;
  docker) docker_compose version ;;
  stop-docker) stop_docker; exit ;;
  *) printf 'Usage: %s {native|kind|docker|stop-docker}\n' "$0" >&2; exit 2 ;;
esac

require uv docker curl shasum
docker info --format 'Docker engine {{.ServerVersion}}'

developer_default=false
if [[ -n "${PENGUIN__GITHUB__TOKEN:-}${PENGUIN__GITHUB__REPOSITORY:-}${PENGUIN__GITHUB__PROJECT_ID:-}" ]]; then
  : "${PENGUIN__GITHUB__TOKEN:?Set the workshop GitHub token}"
  : "${PENGUIN__GITHUB__REPOSITORY:?Set the Calculator repository as OWNER/REPO}"
  : "${PENGUIN__GITHUB__PROJECT_ID:?Set the GitHub Project node ID}"
  export PENGUIN__GITHUB__MCP_ENABLED="${PENGUIN__GITHUB__MCP_ENABLED:-true}"
  developer_default=true
fi

uv run --no-project --python 3.14 python scripts/prepare-models.py

export PENGUIN__DELIVERY__DEVELOPER_ENABLED="${PENGUIN__DELIVERY__DEVELOPER_ENABLED:-$developer_default}"
if [[ "$PENGUIN__DELIVERY__DEVELOPER_ENABLED" == true ]]; then
  ./scripts/build-code-worker.sh "$1"
fi

start_verifier() {
  env -u PENGUIN__GITHUB__TOKEN -u GH_TOKEN -u GITHUB_TOKEN PYTHONPATH=src \
    .venv/bin/python -m penguin_factory.delivery.verifier "ws://127.0.0.1:$PENGUIN_WS_PORT/ws"
}

case "$1" in
  native)
    if [[ "$PENGUIN__DELIVERY__DEVELOPER_ENABLED" != true ]]; then
      uv sync --locked --group embeddings
    fi
    npm --prefix frontend ci
    npm --prefix frontend run build
    ./scripts/install-runtime.sh
    ./scripts/native.sh db >/dev/null
    printf '\nSlimFaaS http://127.0.0.1:8420/\nPenguin Factory http://127.0.0.1:8420/function/api/\n\n'
    exec ./scripts/native.sh up
    ;;
  kind)
    export PENGUIN_FORWARD_PORT="${PENGUIN_FORWARD_PORT:-8424}"
    ./scripts/kubernetes.sh up
    printf '\nSlimFaaS http://127.0.0.1:%s/\nPenguin Factory http://127.0.0.1:%s/function/api/\n\n' \
      "$PENGUIN_FORWARD_PORT" "$PENGUIN_FORWARD_PORT"
    if [[ "$PENGUIN__DELIVERY__DEVELOPER_ENABLED" == true ]]; then
      export PENGUIN_WS_PORT="${PENGUIN_WS_PORT:-8425}"
      ./scripts/kubernetes.sh forward &
      forward_pid=$!
      trap 'kill "$forward_pid" 2>/dev/null || true' EXIT
      start_verifier
    else
      exec ./scripts/kubernetes.sh forward
    fi
    ;;
  docker)
    docker_arch=$(docker info --format '{{.Architecture}}')
    ./scripts/install-llama-linux.sh "$docker_arch"
    docker_compose build api minilm llm tick
    if [[ "$PENGUIN__DELIVERY__DEVELOPER_ENABLED" == true ]]; then
      docker_compose build code-job
    fi
    stop_docker
    # SlimFaaS counts created containers as pending replicas. Seed exited containers
    # so their configurations are discoverable without loading every worker and model.
    export COMPOSE_IGNORE_ORPHANS=true
    for function in knowledge embedding minilm assistant penguin-po penguin-dev manager penguin-qa llm; do
      docker_compose run --no-deps -T --entrypoint /bin/true "$function"
    done
    docker_compose up -d --no-build api slimfaas
    base="http://127.0.0.1:${PENGUIN_DOCKER_PORT:-8426}"
    for ((attempt = 0; attempt < 60; attempt++)); do
      if curl -fs --max-time 3 "$base/ready" >/dev/null \
        && curl -fs --max-time 5 "$base/function/api/health" >/dev/null; then
        printf '\nSlimFaaS %s/\nPenguin Factory %s/function/api/\n\n' "$base" "$base"
        if [[ "$PENGUIN__DELIVERY__DEVELOPER_ENABLED" == true ]]; then
          export PENGUIN_WS_PORT="${PENGUIN_WS_PORT:-8427}"
          start_verifier
        fi
        exit 0
      fi
      sleep 2
    done
    docker_compose ps
    printf 'SlimFaaS or the Factory API did not become ready at %s\n' "$base" >&2
    exit 1
    ;;
esac
