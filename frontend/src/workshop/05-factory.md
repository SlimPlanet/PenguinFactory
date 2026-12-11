## Goal

Turn a scoped calculator requirement into a reviewed specification, publish code on a dedicated branch through the Copilot SDK, and check the exact PR commit.

```mermaid
stateDiagram-v2
    Backlog --> Specification
    Specification --> ToReview
    Specification --> Blocked
    ToReview --> Ready
    Ready --> Queued
    Queued --> Coding
    Coding --> Testing
    Testing --> Review
    Testing --> Failed
    Review --> Done
```

## Exercise

Initialize a project for your fork with `scripts/init-project.py`, then configure its node ID and credentials as described in `docs/github.md`. Open **Software Factory** and add two independent requests such as Decimal addition and Decimal multiplication. See `workshop/fixtures/calculator-cards.md` for the campaign sequence and dependent cards.

The manager delegates specifications through A2A. Edit the brief when clarification is necessary and move it to Backlog. Read each proposed specification and approve it explicitly. A Ready card can be queued once. The code workflow requires a configured local Copilot SDK worker and an independent verifier.

```sh
curl -fsS -X POST http://127.0.0.1:8420/function/manager/tick
curl -fsS http://127.0.0.1:8420/function/api/api/board | jq .
gh pr checks ISSUE_PR_NUMBER -R YOUR_ACCOUNT/PenguinCalculator
```

Open the PR, inspect the selected CI checks, and confirm the tested head SHA matches the board. Merge only after reviewing the acceptance evidence. The calculator starter is a shell until those changes land.

## Files and checkpoint

Read `delivery/domain.py`, `delivery/coordination.py`, and `delivery/developer.py`. If GitHub Projects or the local model is unavailable, continue with the local protocol exercises. Review `PROGRESS.md` for verified runs and published evidence before presenting any live scenario.

## Previous local result

On 11 December 2026 the Copilot SDK generated decimal addition in an isolated
copy of PenguinCalculator. The independent verifier passed all three
arithmetic examples. This was a local qualification. The patch can be used
as prior evidence while a fresh campaign runs.

- [Acceptance result](https://github.com/SlimPlanet/PenguinFactory/blob/main/docs/evidence/native-calculator-sdk.json)
- [Agent-generated patch](https://github.com/SlimPlanet/PenguinFactory/blob/main/docs/evidence/native-calculator-addition.diff)
