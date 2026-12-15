# Architecture and SlimFaaS

Open **Live Stream → Traffic** at the root of BASE. An idle function starts when it receives work. Compare Knowledge before and after its first call. Status reads leave sleeping services untouched.

```mermaid
flowchart LR
    Browser --> SlimFaas
    SlimFaas --> API
    API --> PostgreSQL
    SlimFaas --> SlimData
    API --> MiniLM
    Embedding --> MiniLM
    Tick --> Manager
    Manager -->|A2A| PO
    Manager -->|A2A| Reviewer
    Reviewer -->|A2A| PO
    PO --> Qwen
    Reviewer --> Qwen
    Manager -->|Job| Developer
    Developer --> Qwen
    Developer --> Verifier
    Developer -->|A2A| QA
    Manager --> GitHub
    QA --> GitHub
```

```sh
curl -fsS "$BASE/status-functions" | jq .
curl -fsS "$BASE/function/knowledge/health"
curl -fsS "$BASE/status-functions" | jq '.[] | select(.Name=="knowledge")'
curl -fsS "$BASE/status-jobs" | jq '.[].Name'
```

The ready count for knowledge rises and eventually returns to zero after the idle period. HTTP functions serve requests. The scheduled **penguin-tick** Job calls the Manager and QA. **penguin-developer** starts after approval. An asynchronous request accepted with 202 waits for delivery in SlimData. PostgreSQL keeps documents, attempts and activity history.

[Explore functions and Jobs](https://slimfaas.dev/guided-tour)

![Workshop reference](../evidence/native-dashboard.png)

*Captured on 11 December 2026. The current interface may differ.*
