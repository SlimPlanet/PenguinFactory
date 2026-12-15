# Indexer les règles métier

Dans **Knowledge Base**, sélectionnez `workshop/fixtures/calculator-engineering.md` et cliquez sur **Upload document**. Attendez l’indexation ou exécutez les commandes ci-dessous pour déclencher les livraisons. Dans **Hybrid search**, recherchez `decimal strings and division by zero`.

```mermaid
sequenceDiagram
    API->>PostgreSQL: document + outbox
    Manager->>SlimFaas: /async-function/knowledge/parse
    SlimFaas->>Knowledge: parse
    Knowledge->>PostgreSQL: fragments
    Manager->>SlimFaas: /async-function/embedding
    SlimFaas->>Embedding: batch
    Embedding->>PostgreSQL: pgvector
```

```sh
curl -fsS -X POST "$BASE/function/manager/tick"
curl -fsS "$BASE/function/api/api/documents" | jq .
curl -fsS -X POST "$BASE/function/manager/tick"
curl -fsS -H 'Content-Type: application/json' \
  -d '{"text":"decimal strings and division by zero"}' "$BASE/function/api/api/search" | jq .
```

Vous devez retrouver le nom du document, sa version et le passage sur la division. Téléversez le même fichier une deuxième fois. La version reste inchangée. Si `indexed` vaut zéro, attendez un cycle et consultez la file embedding puis **Dead Letters**. Les Data Files expirent, les sources sont conservées dans PostgreSQL.

![Capture de référence](../evidence/native-knowledge.png)

*Capture du 11 décembre 2026. L’interface peut avoir évolué.*
