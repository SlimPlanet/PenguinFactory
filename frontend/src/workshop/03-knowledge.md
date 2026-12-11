## Goal

Index real engineering rules and see source fragment provenance. Run the same upload twice and check it yields the same document ID.

```mermaid
sequenceDiagram
    Browser->>API: Upload document
    API->>PostgreSQL: Store bytes and stage ingestion
    Manager->>SlimFaaS: Enqueue parse
    SlimFaaS->>Knowledge: Wake and deliver
    Knowledge->>SlimFaaS: Temporary Data File
    Knowledge->>PostgreSQL: Store fragments and batches
    SlimFaaS->>Embedding: Deliver vector jobs
    Embedding->>PostgreSQL: Store vectors
```

## Exercise

Open **Knowledge Base** and upload `workshop/fixtures/calculator-engineering.md`. The timer runs every minute. Send a manual tick to advance each boundary while watching the scheduler.

```sh
export GATEWAY=http://127.0.0.1:8420
curl -fsS -X POST "$GATEWAY/function/manager/tick"
curl -fsS "$GATEWAY/function/api/api/documents"
curl -fsS -X POST "$GATEWAY/function/manager/tick"
curl -fsS -H 'Content-Type: application/json' \
  -d '{"text":"decimal strings and division by zero"}' "$GATEWAY/function/api/api/search"
```

Once the records show indexed fragments, search using the same phrase in the browser. Confirm the result names the source version and fragment position. Reciprocally ranked vector and lexical results use PostgreSQL, and a content hash keys the embedding cache.

## Files and checkpoint

Read `knowledge/domain.py`, `knowledge/storage.py`, `knowledge/embeddings.py`, and the first SQL migration. Use the returned fragments as context for the next chapter. If indexing stalls, inspect the queue and dead letters in SlimFaaS. Encrypted and scanned PDFs need an extractable text version.

## Previous native verification

The capture shows results returned from the indexed engineering document in the
11 December 2026 local Playwright run.

![Real document fragments in the knowledge base](../evidence/native-knowledge.png)
