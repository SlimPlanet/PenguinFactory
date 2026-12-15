# Review the specification

In **Chat**, ask “What must the calculator do when dividing by zero? Cite our engineering rules.” Find the MCP `search_documents` call and the streamed answer. The Manager delegates the card to the Product Owner via A2A. Inspect the advertised skill.

```mermaid
flowchart LR
    Chat -->|AG-UI| Assistant
    Assistant -->|MCP| Library
    Manager -->|A2A| PO
    PO --> Qwen
    Library --> pgvector
```

```sh
curl -fsS "$BASE/function/penguin-po/a2a/.well-known/agent-card.json" | jq .
curl -fsS "$BASE/function/api/api/tasks" | jq .
```

For **Blocked**, clarify the issue brief and move the card back to **Backlog**. At **To Review**, open **Read brief and specification**. Check all four examples and the references. If correct, click **Approve specification**. This authorizes generation and PR creation. The Manager checks the exact published text before advancing from Ready to Queued.

![Workshop reference](../evidence/native-chat.png)

*Captured on 11 December 2026. The current interface may differ.*
