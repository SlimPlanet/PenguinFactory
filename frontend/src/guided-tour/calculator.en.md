# Use the calculator

In your second terminal, from PenguinFactory, fetch your fork. If the directory exists, open it and use `git pull --ff-only origin main` instead of cloning.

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

Open [your calculator](http://127.0.0.1:8410/), select **Add**, enter `1.20` and `2.3` and click **Calculate**. Expect **3.50**. Replace the first number with `abc` and check the error. In a third terminal, confirm the HTTP result.

```sh
curl -fsS http://127.0.0.1:8410/api/calculate -H 'Content-Type: application/json' \
  -d '{"operation":"add","left":"0.1","right":"0.2"}' | jq -e '.result == "0.3"'
```

If the route is missing, check `git remote -v`, the merge and your local branch. Restart Uvicorn after each update.
