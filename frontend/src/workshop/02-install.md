## Goal

Prepare the dependencies before the session and start a local workshop installation. Use the same image and protocol contracts when switching to Kubernetes. The provisional preparation target is 32 GiB of RAM and at least 40 GiB of free disk space.

## Setup

Fork [PenguinFactory](https://github.com/SlimPlanet/PenguinFactory) and [PenguinCalculator](https://github.com/SlimPlanet/PenguinCalculator) under your account. Install uv, Node 22, Git, gh, jq, and Docker or a compatible runtime. Install Kind and kubectl for the alternative cluster mode.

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

Open [the Factory dashboard](http://127.0.0.1:8420/function/api/) and inspect the native dashboard at `http://127.0.0.1:8420/`. On another terminal, confirm the shipped files.

```sh
uv run --locked python scripts/prepare-models.py --verify-only
curl -fsS http://127.0.0.1:8420/function/api/health
```

For Kind, follow `scripts/kubernetes.sh`. Its kubeconfig is isolated under `.local/`. The manifests use `kubectl apply -k`.

```mermaid
flowchart TD
    Workstation --> Native[Native SlimFaaS and PostgreSQL container]
    Workstation --> Kind[Dedicated Kind context]
    Native --> UI[API and web console]
    Kind --> UI
```

## GitHub credentials

Use the smallest credential scope for your Calculator fork and project. The Project integration uses one GitHub credential. The Copilot SDK uses the local model with its OpenAI-compatible provider. Keep tokens out of commands recorded in shell history and out of screenshots. Details are in `docs/github.md`.

## Checkpoint

If the model bundle is still downloading, continue with Knowledge once the embedding files are present. Verify the SHA-256 and set the service start timeouts before moving to the LLM exercise. If the browser fails to load, check the exact path under `/function/api/` and verify the frontend build.

## Previous native verification

This dashboard capture is from the local Playwright run on 11 December 2026.

![Penguin Factory dashboard during the verified native run](../evidence/native-dashboard.png)
