# Architecture

```mermaid
flowchart LR
   Browser <-->|AG-UI| Front[Factory API]
   Front --> SL[SlimFaaS]
   SL --> Assistant
   SL --> Ingest[Knowledge]
   SL --> Embed[Embedding worker]
   Embed -->|Batch| MiniLM[MiniLM via FastEmbed]
   Front -->|Query| MiniLM
   SL --> LLM[llama.cpp]
   Assistant -->|MCP| Front
   Manager -->|A2A| PO[Product Owner]
   Manager -->|A2A| Dev[Developer reviewer]
   Dev -->|A2A clarification| PO
   PO --> LLM
   Dev --> LLM
   QA --> LLM
   Manager --> SQL[(PostgreSQL and pgvector)]
   Manager --> GH[GitHub Projects]
   Ingest --> SQL
   Embed --> SQL
   SL --> SlimData[(SlimData)]
   Manager -->|Job| Developer
   Developer --> Verifier
   Developer -->|A2A repair| QA
   Developer --> SQL
   QA --> GH
```

The API and database stay up to receive input and serve passive views. SlimFaaS
keeps job and queue transport available. Assistant, PO, Knowledge, Embedding,
Manager, developer reviewer, QA, MiniLM and llama.cpp have independent idle policies.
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
A write with an unknown outcome is held for reconciliation. The Manager publishes using
a campaign-specific branch and queries its existing PR before publishing.

```mermaid
sequenceDiagram
    Scheduler->>Manager: Tick
    Manager->>GitHub: Read scoped board
    Manager->>PO: Request a draft with project evidence
    PO->>PostgreSQL: Store task, history and draft
    Manager->>Reviewer: A2A draft ID and context
    Reviewer->>PO: Ask one concrete acceptance question
    PO-->>Reviewer: Revised specification in the same context
    Reviewer-->>Manager: Question and revision ID
    Manager->>GitHub: Publish proposal for human review or clarification
    Human->>GitHub: Move to Ready
    Manager->>PostgreSQL: Claim and stage work
    Manager->>SlimFaaS: POST /job/penguin-developer
    SlimFaaS->>Developer: Start a single attempt
    Developer->>Verifier: Validate approved examples
    opt Failed check and retry available
        Developer->>QA: A2A summary and approved examples
        QA-->>Developer: Diagnosis and correction request
        Developer->>Verifier: Verify new candidate against original cases
    end
    Developer->>PostgreSQL: Store verified output if still active
    Manager->>SlimFaaS: Check Job completion
    Manager->>GitHub: Publish branch and PR
    QA->>GitHub: Check runs for exact head SHA
```

## A2A exchange

The three FastA2A endpoints advertise their skills under
`/function/{name}/a2a/.well-known/agent-card.json`.

| Function | Skill | Structured response |
| --- | --- | --- |
| `penguin-po` | `specification` | Specification with examples and open questions |
| `penguin-dev` | `review` | Draft ID, developer question and PO revision ID |
| `penguin-qa` | `repair` | Diagnosis and proposed correction |

The PO can idle for 60 seconds so that the developer can ask its follow-up
without a second cold start on slower CPUs. Agent discovery and task lookups
retry transient gateway failures. Message submissions are never blindly replayed.
The Manager keeps draft and review receipts from the first stream events.
Each agent retrieves tasks via A2A. The developer checks the draft context
before asking the PO to revise it. The PO reuses its own model history.
The Manager checks both task IDs and the context, retains earlier examples
and blocks open questions in the revision, conflicting results or missing cases.
Draft questions that the PO considers answered stay in the review timeline
for a human to check. Moving a
clarified issue from Blocked to Backlog starts a new conversation.
Only the approved revision can start the separate `penguin-developer` Job.
The default repair budget is one. QA receives approved examples, a summary
and available numeric HTTP observations. Raw process logs stay with the Job.

## Model boundary

Pydantic AI owns chat, tools, and structured validation. Its OpenAI-compatible
provider takes a URL and model identifier from AppSettings. The workshop uses
two independent Kubernetes Deployments in `deploy/kubernetes/inference.yaml`.
Compose uses separate containers and native mode uses separate processes.

| Function | Model and server | Gateway endpoint | Idle timeout |
| --- | --- | --- | --- |
| `minilm` | Multilingual MiniLM-L12-v2 ONNX, FastEmbed | `/function/minilm/v1/embeddings` | 15 s |
| `llm` | Qwen3-4B Q4_K_M, llama.cpp | `/function/llm/v1/chat/completions` | 45 s |

The `embedding` worker reads pending digests, releases its database connection,
batches text through SlimFaaS and updates only missing pgvector entries. The API
and Manager send search queries straight to MiniLM through the gateway. The
worker keeps its original `/index` and `/embed` routes. MiniLM loads its local
ONNX bundle without a database connection. Requests carry model and input
text only. The client checks the model, indices, count and 384 finite values
per vector before writing. Qwen has two slots of 8,192 tokens each.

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

## Job lifecycle

The scheduled penguin-tick Job wakes Manager and QA once per minute.
The same transaction that queues a card inserts a development attempt. An atomic
claim accepts one generator per attempt. The Job receives the attempt UUID, public
repository and default branch. The SDK subprocess has its own environment.
Only the Manager publishes the verified files. It checks the reviewed hash,
base commit, branch and existing PR under the card lock before a write.

Native Jobs call the isolated Docker verifier directly. With Compose or Kind,
the local verifier registers a private virtual function over WebSocket. The Job
sends only Python sources, settings and a bounded list of examples. The worker
reconstructs a temporary directory, validates the paths and runs the same
network-disabled container. The developer container has no Docker socket.

The API subscribes to penguin-activity with BroadcastAll. A Stream notification
signals connected boards over SSE to reload committed records. Reconnecting
browsers also poll the database-backed views. Each outbox key identifies one
publication across retries. The PostgreSQL history survives Stream retention.
