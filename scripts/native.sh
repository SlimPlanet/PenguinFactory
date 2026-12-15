#!/usr/bin/env bash
set -euo pipefail

root=$(cd -- "$(dirname -- "$0")/.." && pwd)
cd "$root"
export PENGUIN_ROOT="$root"
export PENGUIN_LLAMA="${PENGUIN_LLAMA:-$root/.local/llama/llama-b13171/llama-server}"
runtime="${PENGUIN_RUNTIME:-$(cat .local/slimfaas/current 2>/dev/null || true)}"

case "${1:-up}" in
  db)
    if docker inspect penguin-postgres >/dev/null 2>&1; then
      docker start penguin-postgres >/dev/null
    else
      docker run -d --name penguin-postgres \
        --label io.slimplanet.workshop=penguin-factory \
        -e POSTGRES_USER=penguin -e POSTGRES_PASSWORD=workshop-local-only -e POSTGRES_DB=penguin \
        -v penguin-postgres:/var/lib/postgresql/data -p 127.0.0.1:5544:5432 \
        pgvector/pgvector:0.8.2-pg17-bookworm
    fi
    ;;
  stop-db)
    docker stop penguin-postgres
    ;;
  validate|up)
    command="${1:-up}"
    shift || true
    if [[ ! -x "$runtime" ]]; then
      printf '%s\n' "Run scripts/install-runtime.sh first." >&2
      exit 1
    fi
    export Data__DefaultVisibility=Public
    export SlimFaas__DeadLetterQueue__EnableFront=true
    export SlimFaas__DeadLetterQueue__DefaultVisibility=Public
    export SlimFaas__Streams__EnableFront=true
    export SlimFaas__Streams__DefaultVisibility=Public
    exec "$runtime" local "$command" -f deploy/local/slimfaas.local.yaml "$@"
    ;;
  *)
    printf '%s\n' "Usage ./scripts/native.sh [db|validate|up|stop-db]" >&2
    exit 2
    ;;
esac
