# Build the knowledge base

In **Knowledge Base**, select `workshop/fixtures/calculator-engineering.md` and click **Upload document**. Wait for indexing or use these commands to trigger deliveries. Search for `decimal strings and division by zero` with **Hybrid search**.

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

Find the document name, version and passage about division. Upload the same file a second time. Its version stays unchanged. If `indexed` is zero, wait one cycle and inspect the embedding queue and **Dead Letters**. Data Files expire while PostgreSQL retains the source.

## Observe both inference services

The `embedding` worker batches fragments and writes vectors to PostgreSQL. `minilm` runs multilingual MiniLM with FastEmbed. Search queries go directly through the gateway to `minilm`. Chat and agents use `llm`, which serves Qwen3-4B through llama.cpp. On Kubernetes, each model has its own Deployment.

Wait for the replicas to reach zero in **Infrastructure**. Run the command and watch `minilm`. Expect **384** and see MiniLM wake on its own. It can go back to sleep after about 15 idle seconds.

```sh
curl -fsS -H 'Content-Type: application/json' \
  -d '{"model":"sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2","input":"1.20 + 2.3"}' \
  "$BASE/function/minilm/v1/embeddings" | jq '.data[0].embedding | length'
```

![Workshop reference](../evidence/native-knowledge.png)

*Captured on 11 December 2026. The current interface may differ.*
