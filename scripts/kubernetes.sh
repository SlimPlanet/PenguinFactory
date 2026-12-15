#!/usr/bin/env bash
set -euo pipefail

root=$(cd -- "$(dirname -- "$0")/.." && pwd)
cd "$root"
mkdir -p .local
cluster="${PENGUIN_CLUSTER:-penguin-workshop}"
config="${PENGUIN_KUBECONFIG:-$root/.local/kind.kubeconfig}"
node_image="${PENGUIN_KIND_IMAGE:-kindest/node:v1.32.2}"
kube() { kubectl --kubeconfig "$config" --context "kind-$cluster" "$@"; }

case "${1:-up}" in
  up)
    uv run --no-project --python 3.14 python scripts/prepare-models.py --verify-only
    ./scripts/install-llama-linux.sh "$(docker info --format '{{.Architecture}}')"
    if ! kind get clusters | grep -Fxq "$cluster"; then
      kind create cluster --name "$cluster" --kubeconfig "$config" --image "$node_image" --wait 120s
    fi
    docker build --target app -t localhost/penguin-app:0.1.0 .
    if [[ "${PENGUIN__DELIVERY__DEVELOPER_ENABLED:-false}" == true ]]; then
      docker build --target developer -t localhost/penguin-developer:0.1.0 .
      kind load docker-image --name "$cluster" localhost/penguin-developer:0.1.0
    fi
    docker build --target tick -t localhost/penguin-tick:0.1.0 .
    docker build --target embedding -t localhost/penguin-embedding:0.1.0 .
    docker build -f Dockerfile.llm -t localhost/penguin-llm:0.1.0 .
    kind load docker-image --name "$cluster" \
      localhost/penguin-app:0.1.0 localhost/penguin-tick:0.1.0 \
      localhost/penguin-embedding:0.1.0 localhost/penguin-llm:0.1.0
    if [[ -n "${PENGUIN__GITHUB__TOKEN:-}" ]]; then
      github_env=("PENGUIN__DELIVERY__DEVELOPER_ENABLED=${PENGUIN__DELIVERY__DEVELOPER_ENABLED:-false}")
      for key in PENGUIN__GITHUB__{REPOSITORY,PROJECT_ID,CAMPAIGN,TOKEN,MCP_ENABLED,REQUEST_TIMEOUT}; do
        value="${!key:-}"
        if [[ "$value" == *$'\n'* || "$value" == *$'\r'* ]]; then
          printf 'Unexpected line break in %s\n' "$key" >&2
          exit 1
        fi
        if [[ -n "$value" ]]; then github_env+=("$key=$value"); fi
      done
      kube apply -f deploy/kubernetes/namespace.yaml
      printf '%s\n' "${github_env[@]}" | kube -n penguin-factory create secret generic penguin-project \
        --from-env-file=/dev/stdin --dry-run=client -o yaml \
        | kube -n penguin-factory apply --server-side -f -
    fi
    kube apply -k deploy/kubernetes
    kube -n penguin-factory set env deployment/api \
      "PENGUIN__GATEWAY__DASHBOARD_URL=http://127.0.0.1:${PENGUIN_FORWARD_PORT:-8420}"
    if [[ -n "${PENGUIN__GITHUB__TOKEN:-}" ]]; then
      kube -n penguin-factory rollout restart deployment/api deployment/manager deployment/penguin-qa
    fi
    kube -n penguin-factory rollout status statefulset/slimfaas --timeout=150s
    kube -n penguin-factory rollout status deployment/api --timeout=150s
    ;;
  forward)
    ports=("${PENGUIN_FORWARD_PORT:-8420}:5000")
    if [[ "${PENGUIN__DELIVERY__DEVELOPER_ENABLED:-false}" == true ]]; then
      ports+=("${PENGUIN_WS_PORT:-8425}:5003")
    fi
    exec kubectl --kubeconfig "$config" --context "kind-$cluster" -n penguin-factory \
      port-forward --address 127.0.0.1 svc/slimfaas-http "${ports[@]}"
    ;;
  down)
    kube delete -k deploy/kubernetes --ignore-not-found
    ;;
  *) printf 'Use up, forward, or down.\n' >&2; exit 2 ;;
esac
