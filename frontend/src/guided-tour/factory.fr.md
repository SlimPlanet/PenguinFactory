# Vérifier et fusionner la PR

Après les contrôles Ruff, Pyright et les exemples HTTP dans le conteneur isolé, le Manager ouvre une branche et une PR. Dans **Testing**, ouvrez **CI checks**. Le QA compare les contrôles GitHub Actions au commit enregistré. Remplacez 12 par le numéro de votre PR.

```sh
export OWNER="$(gh api user --jq .login)"
export REPO="$OWNER/PenguinCalculator"
export PR=12
gh pr view "$PR" -R "$REPO" --json url,headRefOid,mergeable
gh pr checks "$PR" -R "$REPO"
gh pr diff "$PR" -R "$REPO"
```

Comparez `headRefOid` au champ `execution.head_sha` dans le tableau. Dans **Review**, relisez la gestion de Decimal, les zéros et les entrées invalides. Vérifiez le contrôle **verify** et les éventuelles exigences DCO. Seul l’auteur peut attester sa contribution. Après validation, fusionnez dans le main **de votre fork**. Le QA doit ensuite afficher Done. Un contrôle en échec nécessite d’examiner ses logs.

![Capture de référence](../evidence/live-review-issue-10.png)

*Capture du 11 décembre 2026. L’interface peut avoir évolué.*
