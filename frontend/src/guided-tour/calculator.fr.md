# Utiliser la calculatrice

Dans le second terminal, depuis PenguinFactory, récupérez votre fork. Si le dossier existe, ouvrez-le et exécutez `git pull --ff-only origin main` à la place du clonage.

```sh
cd ..
gh repo clone "$REPO"
cd PenguinCalculator
uv sync --locked
uv run --locked pytest
npm --prefix frontend ci
npm --prefix frontend run build
uv run --locked uvicorn penguin_calculator.app:main --factory --app-dir src --host 127.0.0.1 --port 8410
```

Ouvrez [la calculatrice](http://127.0.0.1:8410/), sélectionnez **Add**, saisissez `1.20` et `2.3` puis cliquez sur **Calculate**. Le résultat doit être **3.50**. Remplacez le premier nombre par `abc`. Vérifiez l’erreur. Dans un troisième terminal, confirmez la réponse HTTP.

```sh
curl -fsS http://127.0.0.1:8410/api/calculate -H 'Content-Type: application/json' \
  -d '{"operation":"add","left":"0.1","right":"0.2"}' | jq -e '.result == "0.3"'
```

Si la route manque encore, contrôlez `git remote -v`, la fusion et la branche locale. Redémarrez Uvicorn après chaque mise à jour.
