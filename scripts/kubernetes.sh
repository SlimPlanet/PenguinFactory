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
    uv run --locked python scripts/prepare-models.py --verify-only
    ./scripts/install-llama-linux.sh
    if ! kind get clusters | grep -Fxq "$cluster"; then
      kind create cluster --name "$cluster" --kubeconfig "$config" --image "$node_image" --wait 120s
    fi
    docker build --target app -t localhost/penguin-app:0.1.0 .
    docker build --target tick -t localhost/penguin-tick:0.1.0 .
    docker build --target embedding -t localhost/penguin-embedding:0.1.0 .
    docker build -f Dockerfile.llm -t localhost/penguin-llm:0.1.0 .
    kind load docker-image --name "$cluster" \
      localhost/penguin-app:0.1.0 localhost/penguin-tick:0.1.0 \
      localhost/penguin-embedding:0.1.0 localhost/penguin-llm:0.1.0
    kube apply -k deploy/kubernetes
    kube -n penguin-factory rollout status statefulset/slimfaas --timeout=150s
    kube -n penguin-factory rollout status deployment/api --timeout=150s
    ;;
  forward)
    exec kubectl --kubeconfig "$config" --context "kind-$cluster" -n penguin-factory \
      port-forward --address 127.0.0.1 svc/slimfaas-http "${PENGUIN_FORWARD_PORT:-8420}:5000"
    ;;
  down)
    kube delete -k deploy/kubernetes --ignore-not-found
    ;;
  *) printf 'Use up, forward, or down.\n' >&2; exit 2 ;;
esac
