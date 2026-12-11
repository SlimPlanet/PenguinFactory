## Goal

Observe request and process lifecycles from the same workshop run. Compare sleeping and active replicas, RSS and latency.

```mermaid
flowchart LR
    Apps[Python and SlimFaaS] -->|OTLP| Collector
    Collector --> Jaeger
    Collector --> MLflow
    Gateway[SlimFaaS metrics] --> Prometheus
    Prometheus --> Grafana
```

## Exercise

Start the observability profile in `deploy/observability` and configure the OTLP endpoint on the Factory processes. Open **Observability** to find workload links. For a qualified card execution, use the stored trace ID and the linked GitHub Actions run.

```sh
curl -fsS http://127.0.0.1:8420/status-functions | jq .
curl -fsS http://127.0.0.1:8420/metrics | head -40
uv run --locked python scripts/qualify.py --gateway http://127.0.0.1:8420
```

Observe the number of llama.cpp replicas before, during, and after the benchmark. Report the first-request elapsed time, warmed model speeds, memory, and CPU separately. The penguins are a visual identity. Resource metrics describe this test environment.

## Files and checkpoint

See `deploy/observability/collector.yaml`, `deploy/observability/prometheus.yml`, and `docs/qualification.md`. Replay an earlier capture when a live step is slow and state the date and source of that run. Use Ctrl+C to stop the native supervisor. Use `scripts/native.sh stop-db` and `scripts/kubernetes.sh down` for the workshop resources created by those scripts. Preserve evidence and merged branches.

## Previous native verification

Playwright captured the live embedding worker after requesting a 384-dimensional
vector on 11 December 2026.

![SlimFaaS reports the embedding worker running](../evidence/native-infrastructure.png)

For the Kind metrics view, apply the separate metrics manifests and forward
Grafana to loopback with the workshop kubeconfig.

```sh
kubectl --kubeconfig .local/kind.kubeconfig --context kind-penguin-workshop \
  apply -k deploy/kubernetes-metrics
kubectl --kubeconfig .local/kind.kubeconfig --context kind-penguin-workshop \
  -n penguin-factory port-forward --address 127.0.0.1 svc/penguin-grafana 3000:3000
```

Grafana captured the real SlimFaaS metrics on Kind on 11 December 2026.

![Grafana panels populated with SlimFaaS metrics on Kind](../evidence/kind-grafana.png)
