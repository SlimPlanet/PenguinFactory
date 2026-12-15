# Add another operation and measure

Create a second card for `subtract`. Specify `0.1 − 0.2 = -0.1` and `5.00 − 1.5 = 3.50` while retaining addition and validation. Include an `add` regression example. Repeat the review through merge, update your fork and try **Subtract**.

## Measure idle resources
In the Factory control terminal, compare replica counts before, during and after a Chat request. In **Live Stream → Traffic**, select the model and open **Logs**.

```sh
export BASE=http://127.0.0.1:8420
curl -fsS "$BASE/status-functions" | jq '.[] | select(.Name=="llm" or .Name=="minilm" or .Name=="embedding")'
curl -fsS "$BASE/data/streams/penguin-activity/functions" | jq .
curl -fsS "$BASE/metrics" | grep 'slimfaas_function' | head
```

Adjust BASE to your port. At idle, confirm both `NumberRequested` and `NumberReady` reach zero. The Stream retains delivery history. On Kind, the [metrics manifests](https://github.com/SlimPlanet/PenguinFactory/tree/main/deploy/kubernetes-metrics) add Grafana.

## Trace a search with OpenTelemetry

If you enabled tracing when starting native mode, run this search twice from the second terminal. Start while `minilm` is asleep, then repeat immediately.

```sh
curl -fsS -H 'Content-Type: application/json' \
  -d '{"text":"decimal strings and division by zero"}' \
  "$BASE/function/api/api/search" | jq 'length'
```

After a few seconds, open **Observability → Jaeger** or [Jaeger](http://127.0.0.1:16686). Under **Service**, select `penguin-api`, then **Find Traces**. Open the two `POST /api/search` traces and compare the time spent calling MiniLM. Switch to `penguin-minilm` to find the model load (`embedding cold start`). If no services appear, check that the collector variable was set in the terminal that launched the Factory.

## Stop and resume
Stop Uvicorn and the launcher with Ctrl+C. From PenguinFactory run `./scripts/native.sh stop-db` for native or `./scripts/workshop.sh stop-docker` for Compose. Kind keeps its cluster when port forwarding stops. Restart the same mode to resume. Preserve the PostgreSQL volumes and campaign settings, then clear the terminal credential with `unset PENGUIN__GITHUB__TOKEN`.

If you started Jaeger, run these commands in the launcher terminal after stopping the Factory.

```sh
./scripts/observe.sh down
unset PENGUIN__TELEMETRY__ENDPOINT
```

![Workshop reference](../evidence/native-infrastructure.png)

*Captured on 11 December 2026. The current interface may differ.*
