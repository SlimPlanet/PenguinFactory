# GitHub Projects and the local Copilot SDK

Use a dedicated public Calculator fork and a separate Project per campaign.
Project writes are scoped to the configured project ID and Calculator repository.
Choose Board layout and group by Status in GitHub Projects.

```sh
gh auth refresh -h github.com -s project
uv run --locked python scripts/init-project.py \
  --owner YOUR_ACCOUNT \
  --repository YOUR_ACCOUNT/PenguinCalculator \
  --title "Penguin Calculator Workshop 01"
```

Organization-owned projects require `--organization`. The current `gh` credential
must authorize Projects V2 mutations and Calculator contents, issues and pull
requests. GitHub documents classic PATs and GitHub App tokens for the Projects
GraphQL examples. An OAuth credential with the `project` scope also works when
the organization permits these operations.

```sh
export PENGUIN__GITHUB__REPOSITORY=YOUR_ACCOUNT/PenguinCalculator
export PENGUIN__GITHUB__PROJECT_ID=PVT_REPLACE_ME
export PENGUIN__GITHUB__CAMPAIGN=workshop-01
# Set PENGUIN__GITHUB__TOKEN from your secret manager.
```

Keep GitHub credentials out of command arguments, browser fields, screenshots,
and diagnostic files. The locally hosted LLM supplies code generation through
the Copilot SDK's OpenAI-compatible provider. It does not need a Copilot
subscription or a second credential.

If the API rejects editing the issue with HTTP 403 or 405, the Factory publishes
the specification as an issue comment. Both the issue-body and comment paths
require the exact stored specification before a human can move the card to Ready.

Set `PENGUIN__GITHUB__MCP_ENABLED=true` to publish issues, comments, feature
branches and pull requests through GitHub's official MCP server. The Factory calls
those tools directly with HTTP POST using the configured credential. It retains
verified source files until publication and checks the contents and parent of the
remote commit against the verified checkout. Projects uses GraphQL over POST.
The code-generation SDK runs under its own configuration.

The Factory records each workflow transition and the agents' progress in the
card timeline. It also queues an issue comment for each entry, using a stable
identifier to recognise a published reply on delivery retries. Comment delivery
and development work have separate outbox entries.

The SDK generates the calculator module as a structured response. The developer
applies safe Ruff formatting, then checks lint and the approved HTTP examples in
the isolated container. Local Pyright must also pass before publication. With
one retry left, the Job requests an A2A diagnosis from QA, then gives the SDK
the proposed correction and local diagnostics. A second failure stops publication.
The QA check on an existing PR observes CI and never rewrites its branch. To use a separate coding model, set
`PENGUIN__MODELS__CODE_LLM_URL` and `PENGUIN__MODELS__CODE_LLM_NAME`.
For the empty calculator starter, the worker supplies the typed HTTP adapter and
the SDK generates the arithmetic function. Existing arithmetic modules are edited
as complete modules. The repair loop runs inside one SlimFaas Job.

After diagnosing a failed coding attempt, use the same campaign settings and
run `PYTHONPATH=src uv run --locked python scripts/retry-development.py ISSUE_NUMBER`.
The command requires the exact reviewed specification and checks that no
branch or pull request exists before requeuing the same issue.

## Developer setup

```sh
./scripts/build-code-worker.sh
export PENGUIN__DELIVERY__DEVELOPER_ENABLED=true
```

The build pins the SDK and its verified in-process runtime. The SDK subprocess
auto-approves its workspace tools. Source writes are restricted to `src/` and
`frontend/src/`. The GitHub publisher runs separately. The independent
verifier checks approved arithmetic examples inside a network-disabled
container with its own filesystem and no publication credential.

Arithmetic exercises use `POST /api/calculate` with `operation`, `left`,
and `right` as JSON strings. A normal response has a string `result`.
Division by zero returns HTTP 422 with `detail.code=division_by_zero`.
UI-only cards need a separately approved acceptance adapter. PR review and
merging remain human. Use the workshop launcher to start the WebSocket verifier in Docker and Kind.
The launcher forwards port 8427 or 8425 on loopback. Keep the terminal open.
For all three modes, stop and retry from the card. The API accepts a JSON body
containing the latest run_id on POST /api/board/{item_id}/stop and /retry.
Use the CLI retry option --gateway for ports other than 8420. A stopped
attempt appears in Failed with the stopped diagnostic. Once publication starts,
inspect GitHub before taking any recovery action.

- [GitHub Projects API authentication](https://docs.github.com/en/issues/planning-and-tracking-with-projects/automating-your-project/using-the-api-to-manage-projects)
- [Copilot SDK local providers](https://github.com/microsoft/copilot-sdk/blob/main/docs/auth/byok.md)
