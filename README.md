# Penguin Factory

An open-source three-hour Devoxx workshop for building a calculator with
event-driven agents. SlimFaaS wakes services on demand and manages durable
HTTP delivery. PostgreSQL and pgvector track the workshop and its knowledge
base. llama.cpp and FastEmbed run local models from verified files.

- [Workshop](https://slimplanet.github.io/PenguinFactory/)
- [Calculator starter](https://github.com/SlimPlanet/PenguinCalculator)
- [Architecture](docs/architecture.md)
- [Qualification and known gaps](PROGRESS.md)
- [Contributing](CONTRIBUTING.md)

## Local setup

```sh
./scripts/preflight.sh
uv sync --locked --group embeddings --group code
npm --prefix frontend ci
npm --prefix frontend run build
uv run --locked python scripts/prepare-models.py
./scripts/install-runtime.sh
./scripts/native.sh db
./scripts/native.sh up
```

Open [the console](http://127.0.0.1:8420/function/api/) or [the SlimFaaS dashboard](http://127.0.0.1:8420).
Upload `workshop/fixtures/calculator-engineering.md` and watch ingestion.
For a dedicated Kind installation, use `./scripts/kubernetes.sh up` and
`./scripts/kubernetes.sh forward`. Setup and acceptance evidence are in the workshop.

## Verify the build

```sh
uv run --locked ruff check src tests
uv run --locked pyright
uv run --locked pytest
npm --prefix frontend ci
npm --prefix frontend run build
cd frontend
npx playwright install chromium
npm run e2e
```

Run Playwright against the deployed workshop instance. The model workload needs
the verified llama.cpp bundle and the engineering document. Integration
credential setup is in [GitHub Projects and Copilot](docs/github.md).

## License

[MIT](LICENSE). Upstream model and runtime licenses are tracked in [qualification](docs/qualification.md).
