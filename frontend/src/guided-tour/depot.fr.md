# Créer le dépôt du projet

Ouvrez [PenguinCalculator](https://github.com/SlimPlanet/PenguinCalculator) et cliquez sur **Fork → Create fork**. Choisissez votre compte personnel, le nom PenguinCalculator et la branche main. C’est dans cette copie que les agents ouvriront leurs issues et PR.

1. Dans votre fork, activez **Settings → General → Features → Issues**.
2. Ouvrez **Actions** et autorisez les workflows du fork après les avoir lus.
3. Vérifiez la présence de **Calculator CI** et du job **verify** dans `.github/workflows/ci.yml`.

Le starter contient un formulaire React et un routeur vide. Vous ajouterez le calcul en suivant une carte. Dans le terminal de la Factory, configurez le nom de votre fork.

```sh
gh auth login --hostname github.com --web --git-protocol https
export OWNER="$(gh api user --jq .login)"
export PENGUIN__GITHUB__REPOSITORY="$OWNER/PenguinCalculator"
gh repo view "$PENGUIN__GITHUB__REPOSITORY" --json url,hasIssuesEnabled,isFork
```

L’URL doit appartenir à votre compte. Vérifiez `hasIssuesEnabled: true` et `isFork: true`. Gardez ce terminal ouvert.
