# Build the knowledge base

In **Knowledge Base**, select `workshop/fixtures/calculator-engineering.md` and click **Upload document**. Wait for indexing or use these commands to trigger deliveries. Search for `decimal strings and division by zero` with **Hybrid search**.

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

Find the document name, version and passage about division. Upload the same file a second time. Its version stays unchanged. If `indexed` is zero, wait one cycle and inspect the embedding queue and **Dead Letters**. Data Files expire while PostgreSQL retains the source.

![Workshop reference](../evidence/native-knowledge.png)

*Captured on 11 December 2026. The current interface may differ.*
