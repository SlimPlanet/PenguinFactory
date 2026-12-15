# Review the specification

In **Chat**, ask “What must the calculator do when dividing by zero? Cite our engineering rules.” Find the MCP `search_documents` call and the streamed answer.

## Follow an A2A conversation

Open **Chat → A2A tasks** and find the group for your feature. The Manager asks the Product Owner (PO) for a draft, then sends it to `penguin-dev` for review. The developer asks the PO a question directly. The PO revises the acceptance criteria. Expand **Task** under each step. The three tasks have distinct IDs and share one `context_id`.

Compare the draft and revision. For `1.20 + 2.3`, the result must keep the trailing zero in `3.50`. Find the rule explaining why. Check each **Draft question** against the revised criteria, including any new examples. Conflicting results or an **Open question** in the revision block the card.

```mermaid
sequenceDiagram
    Manager->>PO: A2A · specification
    PO-->>Manager: draft_id
    Manager->>Developer: A2A · review
    Developer->>PO: A2A · question
    PO-->>Developer: revision_id
    Developer-->>Manager: draft_id, question, revision_id
    Manager->>GitHub: To Review / Blocked
```

```sh
for agent in penguin-po penguin-dev penguin-qa; do
  curl -fsS "$BASE/function/$agent/a2a/.well-known/agent-card.json" | jq '.skills[].id'
done
curl -fsS "$BASE/function/api/api/tasks" | jq '.[] | [.context_id, .metadata.skill, .status.state]'
```

For **Blocked**, read the questions on the card. Edit the original GitHub issue brief, above the generated specification if present. For example, clarify that operands allow up to 40 digits before the decimal point and 20 after it with no rounding. Move the card back to **Backlog**. Look for a new conversation ID.

At **To Review**, open **Read brief and specification**. Check the four examples from the brief, every case added during review and all references. If correct, click **Approve specification**. This authorizes generation and PR creation. The Manager checks the exact published text before advancing from Ready to Queued.

## Try it without GitHub

With the Factory running, launch the exercise from the PenguinFactory root. The agents process a sample brief. The exercise then simulates a result of `3.5` instead of `3.50` and asks the live QA agent for a correction. Find the new conversation in **Chat**. This creates no issue or PR.

```sh
PYTHONPATH=src uv run --locked python scripts/verify-collaboration.py --gateway "$BASE"
```

![Workshop reference](../evidence/native-chat.png)

*Captured on 11 December 2026. The current interface may differ.*
