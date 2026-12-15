# Penguin Factory

An open-source three-hour Devoxx workshop for building a calculator with
event-driven agents. SlimFaaS wakes services on demand and manages durable
HTTP delivery. PostgreSQL and pgvector track the workshop and its knowledge
base. llama.cpp and FastEmbed run local models from verified files.

- [English project guide](https://slimplanet.github.io/PenguinFactory/guided-tour/?lang=en)
- [Three-hour workshop](https://slimplanet.github.io/PenguinFactory/workshop/)
- [Projet complet en français](https://slimplanet.github.io/PenguinFactory/guided-tour/)
- [Calculator starter](https://github.com/SlimPlanet/PenguinCalculator)
- [Architecture](docs/architecture.md)
- [Qualification and known gaps](PROGRESS.md)
- [Contributing](CONTRIBUTING.md)

## Local setup

After cloning, pick one mode.

| Mode | Command | SlimFaaS dashboard |
| --- | --- | --- |
| SlimFaaS native | `./scripts/workshop.sh native` | [localhost:8420](http://127.0.0.1:8420/) |
| Kubernetes with Kind | `./scripts/workshop.sh kind` | [localhost:8424](http://127.0.0.1:8424/) |
| Docker Compose | `./scripts/workshop.sh docker` | [localhost:8426](http://127.0.0.1:8426/) |

Open `/function/api/` on the selected port and upload
`workshop/fixtures/calculator-engineering.md`. In the SlimFaaS dashboard, open
**Live Stream → Traffic**, select a running replica, then open **Logs**.
The guided tour covers prerequisites, GitHub setup and the first exercise.
With GitHub configured, each approved calculator card gets its own SlimFaas Job.
In Compose and Kind, keep the launcher open for the local WebSocket verifier.
Read [the upgrade instructions](docs/upgrade.md) before reusing a previous deployment.

## Verify the build

```sh
uv sync --locked --group code --group embeddings --group verifier
uv run --locked ruff check src tests
uv run --locked pyright
uv run --locked pytest
npm --prefix frontend ci
npm --prefix frontend run build
cd frontend
npx playwright install chromium
npm run pages
npm run test:pages
npm run e2e
```

Run Playwright against the deployed workshop instance. The model workload needs
the verified llama.cpp bundle and the engineering document. Integration
credential setup is in [GitHub Projects and Copilot](docs/github.md).

## License

[MIT](LICENSE). Upstream model and runtime licenses are tracked in [qualification](docs/qualification.md).
