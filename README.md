# Penguin Factory

An open-source three-hour Devoxx workshop for building a calculator with
event-driven agents. SlimFaaS wakes services on demand and manages durable
HTTP delivery. PostgreSQL and pgvector track the workshop and its knowledge
base. llama.cpp and FastEmbed run local models from verified files.

- [Workshop](https://slimplanet.github.io/PenguinFactory/)
- [Guide d’installation pas à pas](https://slimplanet.github.io/PenguinFactory/guided-tour/)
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
Use the native mode with GitHub credentials for the complete developer loop.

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
