# Add another operation and measure

Create a second card for `subtract`. Specify `0.1 − 0.2 = -0.1` and `5.00 − 1.5 = 3.50` while retaining addition and validation. Include an `add` regression example. Repeat the review through merge, update your fork and try **Subtract**.

## Measure idle resources
In the Factory control terminal, compare replica counts before, during and after a Chat request. In **Live Stream → Traffic**, select the model and open **Logs**.

```sh
export BASE=http://127.0.0.1:8420
curl -fsS "$BASE/status-functions" | jq '.[] | select(.Name=="llm" or .Name=="embedding")'
curl -fsS "$BASE/data/streams/penguin-activity/functions" | jq .
curl -fsS "$BASE/metrics" | grep 'slimfaas_function' | head
```

Adjust BASE to your port. At idle, confirm both `NumberRequested` and `NumberReady` reach zero. The Stream retains delivery history. On Kind, the [metrics manifests](https://github.com/SlimPlanet/PenguinFactory/tree/main/deploy/kubernetes-metrics) add Grafana.

## Stop and resume
Stop Uvicorn and the launcher with Ctrl+C. From PenguinFactory run `./scripts/native.sh stop-db` for native or `./scripts/workshop.sh stop-docker` for Compose. Kind keeps its cluster when port forwarding stops. Restart the same mode to resume. Preserve the PostgreSQL volumes and campaign settings, then clear the terminal credential with `unset PENGUIN__GITHUB__TOKEN`.

![Workshop reference](../evidence/native-infrastructure.png)

*Captured on 11 December 2026. The current interface may differ.*
