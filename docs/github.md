# GitHub Projects and Copilot

Use a dedicated public Calculator fork and a separate Project per campaign.
Project writes are scoped to the configured project ID and the selected repository.
Use the Projects web UI to select Board layout and group by Status.

```sh
uv run --locked python scripts/init-project.py \
  --owner YOUR_ACCOUNT \
  --repository YOUR_ACCOUNT/PenguinCalculator \
  --title "Penguin Calculator Workshop 01"
```

Organization-owned projects require `--organization`. The current `gh` credential
must authorize Projects V2 mutations. An OAuth credential with the `project`
scope can be used if the organization permits it. GitHub documents classic PATs
and GitHub App tokens for the Projects GraphQL examples. An organization-scoped
token may be required for repository or organization Project writes.

Copilot CLI supports its own OAuth flow, GitHub CLI OAuth fallback, and personal
fine-grained PATs with **Copilot Requests**. Classic PATs are rejected by
Copilot CLI. Organization policies and the subscription apply to all supported
credentials. The Factory has independent Project and Copilot settings so a
workshop can keep publication credentials away from the code agent.

```sh
export PENGUIN__GITHUB__REPOSITORY=YOUR_ACCOUNT/PenguinCalculator
export PENGUIN__GITHUB__PROJECT_ID=PVT_REPLACE_ME
export PENGUIN__GITHUB__CAMPAIGN=workshop-01
# Set PENGUIN__GITHUB__TOKEN from your secret manager.
# Set PENGUIN__DELIVERY__COPILOT_TOKEN independently.
```

Run the credential test from an authorized environment. Never paste a token
into a command argument, a browser field in Penguin Factory, a screenshot,
or a diagnostic attachment. Review available Copilot usage and billing before
starting a live campaign. The starter can be built and tested without access
to Copilot.

The current native developer path requires the trusted verifier image. The
ordinary local and Kubernetes profiles leave development disabled pending that
prerequisite. A developer process may only push its workshop branch and create
a PR, and humans retain merge privileges.

- [GitHub Projects API authentication](https://docs.github.com/en/issues/planning-and-tracking-with-projects/automating-your-project/using-the-api-to-manage-projects)
- [Copilot CLI authentication](https://docs.github.com/en/copilot/how-tos/copilot-cli/set-up-copilot-cli/authenticate-copilot-cli)

## Native code container

Build the pinned Copilot image and the independent arithmetic verifier with
`scripts/build-code-worker.sh`. Provide a dedicated local container network for
the Copilot API egress and set `PENGUIN__DELIVERY__CODE_NETWORK` to its name.
The runner mounts a copy of the calculator checkout and passes Copilot its own
credential. A separate network-disabled verifier executes approved arithmetic
examples over loopback against the candidate FastAPI process.

The arithmetic workshop transport is `POST /api/calculate` with
`operation`, `left`, and `right` as JSON strings. A normal response has
a string `result`. Division by zero returns HTTP 422 with
`detail.code=division_by_zero`. This is a contract for the exercises.

Set `PENGUIN__DELIVERY__DEVELOPER_ENABLED=true` only after the network and image
are ready, and budget a live campaign through the trusted workflow. The
current verifier automates arithmetic examples. UI-only cards need a separately
approved test harness. The Kubernetes developer is disabled because its pod
does not have access to the native container runner.
