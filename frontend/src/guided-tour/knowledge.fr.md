# Indexer les règles métier

Dans **Knowledge Base**, sélectionnez `workshop/fixtures/calculator-engineering.md` et cliquez sur **Upload document**. Attendez l’indexation ou exécutez les commandes ci-dessous pour déclencher les livraisons. Dans **Hybrid search**, recherchez `decimal strings and division by zero`.

```mermaid
sequenceDiagram
    API->>PostgreSQL: document + outbox
    Manager->>SlimFaas: /async-function/knowledge/parse
    SlimFaas->>Knowledge: parse
    Knowledge->>PostgreSQL: fragments
    Manager->>SlimFaas: /async-function/embedding/index
    SlimFaas->>Embedding: batch
    Embedding->>SlimFaas: /function/minilm/v1/embeddings
    SlimFaas->>MiniLM: input
    MiniLM-->>Embedding: 384 floats / fragment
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

## Observer les deux services d’inférence

Le worker `embedding` prépare les lots et écrit les vecteurs dans PostgreSQL. `minilm` exécute FastEmbed avec MiniLM multilingue. Les recherches passent directement par la passerelle vers `minilm`. Le chat et les agents utilisent `llm`, qui sert Qwen3-4B avec llama.cpp. Sous Kubernetes, chaque modèle dispose de son propre Deployment.

Attendez le retour à zéro des réplicas dans **Infrastructure**. Exécutez cette commande, puis observez `minilm`. Vous devez obtenir **384** et voir MiniLM démarrer seul. Après environ 15 secondes sans appel, il peut se rendormir.

```sh
curl -fsS -H 'Content-Type: application/json' \
  -d '{"model":"sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2","input":"1.20 + 2.3"}' \
  "$BASE/function/minilm/v1/embeddings" | jq '.data[0].embedding | length'
```

![Capture de référence](../evidence/native-knowledge.png)

*Capture du 11 décembre 2026. L’interface peut avoir évolué.*
