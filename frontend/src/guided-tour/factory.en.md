# Review and merge the PR

After Ruff, Pyright and isolated HTTP examples pass, the Manager opens a branch and PR. In **Testing**, open **CI checks**. QA matches GitHub Actions checks with the recorded commit. Replace 12 with your PR number.

```sh
export OWNER="$(gh api user --jq .login)"
export REPO="$OWNER/PenguinCalculator"
export PR=12
gh pr view "$PR" -R "$REPO" --json url,headRefOid,mergeable
gh pr checks "$PR" -R "$REPO"
gh pr diff "$PR" -R "$REPO"
```

Compare `headRefOid` with `execution.head_sha` on the board. In **Review**, inspect Decimal handling, trailing zeros and invalid input. Check **verify** and any DCO requirements. Only the contributor can attest to their contribution. After review, merge into **your fork’s main**. QA should advance to Done. Inspect the logs of any failing check.

![Workshop reference](../evidence/live-review-issue-10.png)

*Captured on 11 December 2026. The current interface may differ.*
