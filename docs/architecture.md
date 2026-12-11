# Architecture

```mermaid
flowchart LR
   Browser <-->|AG-UI| Front[Factory API]
   Front --> SL[SlimFaaS]
   SL --> Assistant
   SL --> Ingest[Knowledge]
   SL --> Embed[FastEmbed]
   SL --> LLM[llama.cpp]
   Assistant -->|MCP| Front
   Manager -->|A2A| PO[Product Owner]
   PO --> LLM
   Manager --> SQL[(PostgreSQL and pgvector)]
   Manager --> GH[GitHub Projects]
   Ingest --> SQL
   Embed --> SQL
   SL --> SlimData[(SlimData)]
   Developer --> GH
   QA --> GH
```

The API and database stay up to receive input and serve passive views. SlimFaaS
keeps job and queue transport available. Assistant, PO, Knowledge, Embedding,
Manager, QA, Developer, and llama.cpp have independent start and idle policies.
Workstation dashboards use loopback. The Kubernetes Services are internal and
the bootstrap script exposes a local port-forward.

## Durability and side effects

A PostgreSQL transaction saves upload bytes and stages the parse delivery.
The scheduler drives the outbox. Sending before acknowledging its row can
produce duplicate deliveries. Document row locks, immutable content hashes,
idempotent embedding jobs and transactional card moves make replays safe.
Advisory locks serialize work per card across replicas.

GitHub Projects holds the business status. The ledger records technical
checkpoints and the approved specification hash. A project move to Ready
is accepted only when the reviewed specification matches the stored rendering.
Checks run by GitHub Actions only count for the recorded head SHA. A human
merges and QA observes the merge before completing the card.

Issue creation stamps a request marker and marks its local attempt before the
GitHub write. On retry it attempts to discover the corresponding remote issue.
A write with an unknown outcome is held for reconciliation. The developer uses
a campaign-specific branch and queries its existing PR before publishing.

```mermaid
sequenceDiagram
    Scheduler->>Manager: Tick
    Manager->>GitHub: Read scoped board
    Manager->>PO: A2A message/send
    PO->>PostgreSQL: Store task and result
    Manager->>GitHub: Record vetted proposal
    Human->>GitHub: Move to Ready
    Manager->>PostgreSQL: Claim and stage work
    Manager->>SlimFaaS: Submit async developer call
    Developer->>GitHub: Publish branch and PR
    QA->>GitHub: Check runs for exact head SHA
```

## Model boundary

Pydantic AI owns chat, tools, and structured validation. Its OpenAI-compatible
provider takes a URL and model identifier from AppSettings. The workshop uses
FastEmbed with a model path and offline mode. llama.cpp and FastEmbed each run
in their own process or container. LiteLLM is an optional future adapter when
an integration requires a provider interface that differs from OpenAI's API.

## Local code generation

Penguin Developer uses the Microsoft Copilot SDK in a separate process. The
SDK uses its in-process runtime and sends OpenAI Chat Completions to the same
llama.cpp service as the other agents. BYOK mode disables GitHub-hosted
inference. The SDK runs in allow-all mode and approves its configured tool
calls immediately.

The SDK receives workspace inspection and source-writing tools. It has no
shell execution tool, repository credentials, or Kubernetes access. The
controller handles publication independently and uses a network-disabled
container to run the candidate against the human-approved arithmetic examples.
