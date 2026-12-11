## Goal

Observe a request waking a service, then follow a queued task into a worker. Learn which processes stay up and which SlimFaaS can stop.

```mermaid
flowchart LR
    Browser --> Gateway[SlimFaaS]
    Gateway --> UI[Factory API]
    Gateway --> Worker[Sleeping workers]
    Gateway --> Model[Shared llama.cpp]
    Worker --> DB[(PostgreSQL and pgvector)]
    Gateway --> State[(SlimData)]
```

With native SlimFaaS, one supervisor runs the gateway and starts functions as host processes. On Kubernetes, the gateway watches the namespace and scales deployments. SlimData persists SlimFaaS queue and routing state. PostgreSQL persists application state, including the outbox and the results of document processing.

## Exercise

Start with the [official guided tour](https://slimfaas.dev/guided-tour). Its Fibonacci example demonstrates synchronous HTTP, durable asynchronous acceptance, and the difference between retained Streams and ephemeral Events. After installation, run the same observations against the Factory deployment.

```sh
export FACTORY_GATEWAY=http://127.0.0.1:8420
curl -fsS "$FACTORY_GATEWAY/ready"
curl -fsS "$FACTORY_GATEWAY/status-functions" | jq .
curl -fsS "$FACTORY_GATEWAY/function/knowledge/health"
curl -fsS "$FACTORY_GATEWAY/status-functions" | jq '.[] | select(.Name=="knowledge")'
```

The health request goes through the gateway and wakes Knowledge. The status route reads the gateway's view of replicas. After the idle window, requested and ready replicas should both return to zero. A Kubernetes readiness probe goes to an existing pod directly. It does not go through the public wake endpoint.

## Files and checkpoint

Open `deploy/local/slimfaas.local.yaml` and compare the wake/idle annotations to `deploy/kubernetes/functions.yaml`. Open the SlimFaaS dashboard at the gateway URL. If the gateway is unavailable, the architecture diagram and the guided tour still let you follow the next exercise.
