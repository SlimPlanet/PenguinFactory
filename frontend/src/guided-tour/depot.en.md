# Create the project repository

Open [PenguinCalculator](https://github.com/SlimPlanet/PenguinCalculator) and choose **Fork → Create fork**. Use your personal account, keep the name PenguinCalculator and select main. Agents will create issues and pull requests in your copy.

1. In your fork, enable **Settings → General → Features → Issues**.
2. Open **Actions** and enable workflows after reviewing them.
3. Confirm that **Calculator CI** contains the **verify** job in `.github/workflows/ci.yml`.

The starter includes a React form and an empty router. Your first card will add the calculation. Set the fork name in the Factory terminal.

```sh
gh auth login --hostname github.com --web --git-protocol https
export OWNER="$(gh api user --jq .login)"
export PENGUIN__GITHUB__REPOSITORY="$OWNER/PenguinCalculator"
gh repo view "$PENGUIN__GITHUB__REPOSITORY" --json url,hasIssuesEnabled,isFork
```

Check that the URL belongs to you and both `hasIssuesEnabled` and `isFork` are true. Keep this terminal open.
