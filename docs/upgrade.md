# Upgrading the workshop to SlimFaas 0.91.0

1. Finish in-flight HTTP developer work before upgrading. Record outstanding
   pull requests and their head SHAs. Pause new approvals and stop the old
   workshop launcher. For Kind, stop the old SlimFaas StatefulSet before
   replacing it. Drain all old queue entries first.
2. Back up PostgreSQL and the stopped SlimData directory or volume. Keep the
   original manifest and the old runtime. Native state is in
   `.local/slimdata`. The Docker orchestrator resets its SlimData state at
   startup. Preserve the PostgreSQL volume and complete pending deliveries.
3. Upgrade all members together. SlimData now uses SLDC/7. Do not mix protocols.
   Run the same workshop launcher in the chosen mode. The native installer
   selects a versioned directory after a SHA-256 check. The API applies migration
   006 on startup to flag interrupted legacy HTTP deliveries. Migration 007
   adds the developer review task ID to cards. Rebuild the app, minilm and llm
   images together. Check that `penguin-dev`, `minilm`, `embedding` and `llm`
   appear in `/status-functions`. Existing 384-dimensional vectors remain valid. Remove the obsolete developer
   Deployment in an existing workshop namespace once old deliveries have drained.
4. Check /ready and /status-jobs, the board and the latest verified head.
   Reconcile any published branch before requeuing a card. For rollback, stop
   all new processes and restore both backups with the previous manifests.
   Never reuse a new log with the previous binary.

See the [SlimData protocol notes](https://slimfaas.dev/data-sets) and
[Stream delivery semantics](https://slimfaas.dev/streams).

## Maintenance

The two repositories group Dependabot security fixes for uv, npm, Docker and
GitHub Actions. Scheduled version PRs are disabled. After the changes land in
each default branch, enable Dependabot alerts and automated security updates
in that repository. Do not store an administration token in CI.

Python 3.14 and Node 26 LTS are used throughout the workshop. Pydantic AI
2.81.0 requires FastMCP below 4.2.6 for its MCP integration. Keep 4.2.5 until
the upstream constraint changes. The Copilot SDK provides the CLI version
used by the verified runtime installer.
