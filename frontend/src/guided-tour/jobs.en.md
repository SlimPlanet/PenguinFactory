# Stop and retry a Job

Expand **Tentatives** on the card and note the Job ID. Look for **penguin-developer** in SlimFaas Jobs. **Voir les logs** displays process output while it is retained. Only one card generates code at a time.

```mermaid
stateDiagram-v2
    Ready --> Queued
    Queued --> Coding
    Coding --> Failed
    Failed --> Ready
    Coding --> Testing
    Testing --> Review
    Review --> Done
```

```sh
curl -fsS "$BASE/job/penguin-developer" | jq '.[] | {Name,Id,Status}'
curl -fsS "$BASE/function/api/api/board" | jq '.[] | {issue:.content.number,runs}'
```

## Recovery exercise
Before publication, click **Arrêter** in the Factory. The attempt becomes **stopped** and the card moves to **Failed**. Click **Relancer** to start a fresh attempt on the same issue. Compare their IDs. The cancelled output cannot be published.

If the verifier is unavailable under Docker or Kind, restart the workshop launcher. If a branch or PR already exists, inspect it first. Retry requires an unchanged specification. Logs expire after one hour. PostgreSQL retains the history.
