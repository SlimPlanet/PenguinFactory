# Connect GitHub Projects

## Authorize the project
Your account needs access to edit the Project, issues, branches and PRs on the fork and read CI checks. Add the `project` scope with [GitHub CLI](https://cli.github.com/manual/gh_auth_refresh). Keep tokens in the shell, out of tracked files, screenshots and logs. The SDK uses the local model without a Copilot subscription.

The script below creates a dedicated board and links your fork. Use a fresh campaign name for each group.

```sh
gh auth refresh --hostname github.com --scopes project
export PENGUIN__GITHUB__TOKEN="$(gh auth token --hostname github.com)"
export PENGUIN__GITHUB__CAMPAIGN=lab-01
uv run --no-project --python 3.14 python scripts/init-project.py \
  --owner "$OWNER" --repository "$PENGUIN__GITHUB__REPOSITORY" \
  --title "Penguin Calculator $PENGUIN__GITHUB__CAMPAIGN"
```

Open the printed URL, choose **Board**, group by **Status** and save. Put the printed `PVT_…` identifier in the next command.

```sh
export PENGUIN__GITHUB__PROJECT_ID=PVT_REPLACE_ME
```

Check the eleven statuses from Backlog to Failed. For an organization project, add `--organization` and adjust OWNER. For a 403, check SSO authorization and Projects access. [GitHub permissions](https://docs.github.com/en/issues/planning-and-tracking-with-projects/automating-your-project/using-the-api-to-manage-projects).
