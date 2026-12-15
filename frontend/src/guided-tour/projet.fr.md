# Connecter GitHub Projects

## Autoriser le projet
Le compte doit pouvoir modifier le Project, les issues, les branches et les PR du fork et lire les contrôles CI. Avec [GitHub CLI](https://cli.github.com/manual/gh_auth_refresh), ajoutez le scope `project`. Gardez le jeton dans le terminal, hors des fichiers suivis, captures et journaux. Le SDK utilise le modèle local sans abonnement Copilot.

Le script suivant crée un tableau dédié et le lie au fork. Choisissez un nom de campagne inédit pour chaque groupe.

```sh
gh auth refresh --hostname github.com --scopes project
export PENGUIN__GITHUB__TOKEN="$(gh auth token --hostname github.com)"
export PENGUIN__GITHUB__CAMPAIGN=lab-01
uv run --no-project --python 3.14 python scripts/init-project.py \
  --owner "$OWNER" --repository "$PENGUIN__GITHUB__REPOSITORY" \
  --title "Penguin Calculator $PENGUIN__GITHUB__CAMPAIGN"
```

Ouvrez l’URL affichée. Sélectionnez **Board**, regroupez par **Status** et enregistrez. Copiez l’identifiant `PVT_…` dans la commande suivante.

```sh
export PENGUIN__GITHUB__PROJECT_ID=PVT_REMPLACER
```

Vérifiez les onze statuts, de Backlog à Failed. Pour un projet d’organisation, ajoutez `--organization` et adaptez OWNER. En cas de 403, vérifiez l’autorisation SSO et l’accès à Projects. [Détails des droits GitHub](https://docs.github.com/en/issues/planning-and-tracking-with-projects/automating-your-project/using-the-api-to-manage-projects).
