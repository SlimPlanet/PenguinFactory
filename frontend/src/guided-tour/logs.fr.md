# Ajouter une opération et mesurer

Créez une seconde carte pour `subtract`. Demandez `0.1 − 0.2 = -0.1` et `5.00 − 1.5 = 3.50` en préservant l’addition et les règles de validation. Incluez un exemple de non-régression `add`. Répétez la revue jusqu’à la fusion, mettez à jour le fork et essayez **Subtract**.

## Mesurer le retour au repos
Dans le terminal de contrôle de la Factory, observez les réplicas avant, pendant et après une question dans Chat. Dans **Live Stream → Traffic**, sélectionnez le modèle puis **Logs**.

```sh
export BASE=http://127.0.0.1:8420
curl -fsS "$BASE/status-functions" | jq '.[] | select(.Name=="llm" or .Name=="embedding")'
curl -fsS "$BASE/data/streams/penguin-activity/functions" | jq .
curl -fsS "$BASE/metrics" | grep 'slimfaas_function' | head
```

Adaptez BASE à votre port. Une fois au repos, vérifiez `NumberRequested` et `NumberReady` à zéro. Le Stream garde l’historique des livraisons. Sur Kind, les [manifestes de métriques](https://github.com/SlimPlanet/PenguinFactory/tree/main/deploy/kubernetes-metrics) ajoutent Grafana.

## Arrêter et reprendre
Arrêtez Uvicorn et le lanceur avec Ctrl+C. Depuis PenguinFactory, utilisez `./scripts/native.sh stop-db` en natif ou `./scripts/workshop.sh stop-docker` en Compose. Kind garde son cluster après la fermeture du tunnel. Relancez la commande du même mode pour reprendre. Conservez les volumes PostgreSQL et les variables de campagne, puis retirez le jeton du terminal avec `unset PENGUIN__GITHUB__TOKEN`.

![Capture de référence](../evidence/native-infrastructure.png)

*Capture du 11 décembre 2026. L’interface peut avoir évolué.*
