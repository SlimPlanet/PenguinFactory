## Goal

Send a streaming conversation over AG-UI, verify a read-only MCP tool call, and inspect the A2A agent card and task results.

```mermaid
flowchart LR
    UI -->|AG-UI| Assistant
    Assistant -->|MCP| Library
    Manager -->|A2A| PO[Product Owner]
    Assistant -->|OpenAI chat| LLM[llama.cpp]
    PO -->|JSON schema| LLM
    Library -->|Hybrid search| DB[(PostgreSQL)]
```

## Exercise

In **Chat**, ask “What must the calculator do when dividing by zero? Cite our engineering rules.” Watch for a `search_documents` tool result and a source in the answer. Cancel a long response and observe the browser return to an idle state.

```sh
export GATEWAY=http://127.0.0.1:8420
curl -fsS "$GATEWAY/function/penguin-po/a2a/.well-known/agent-card.json" | jq .
curl -fsS "$GATEWAY/function/llm/v1/models" | jq .
```

The A2A card advertises the specification skill. A real submission creates a task. Find the task ID under Chat and inspect its state and artifacts. A tool error or an invalid structured result needs investigation before trusting the output.

## Files and checkpoint

Read `agents/models.py`, `agents/a2a.py`, and the AG-UI client in `frontend/src/client.ts`. Pydantic AI calls the OpenAI-compatible API directly. Changing the model URL, identifier, and optional key in AppSettings switches providers. A LiteLLM proxy would add another persistent process, so the baseline uses the direct integration.

If the LLM is still warming or a provider declines an operation, the A2A card is independently inspectable. Continue to the GitHub board exercise with the source documents you already ingested.

## Previous native verification

Playwright captured the answer to a real document question on 11 December 2026.

![AG-UI chat response with a real MCP tool call](../evidence/native-chat.png)
