# Prepare your computer

You will ship decimal addition in your own repository. The browser will send two strings to FastAPI and display **3.50** for **1.20 + 2.3**. The Qwen model runs locally. You can follow this guide with a free GitHub account and a public repository.

## Before you begin
Use Bash on macOS or Linux. Windows users can run Bash in WSL 2 with Docker integration. The reference workstation has 48 GiB of RAM. Allow an estimated 32 GiB RAM and 40 GiB free disk space for the lab. Initial downloads may take a while.

Install [Git](https://git-scm.com/downloads), [GitHub CLI](https://cli.github.com/), [uv](https://docs.astral.sh/uv/getting-started/installation/), [Node.js 26 LTS](https://nodejs.org/), [Docker with Compose](https://docs.docker.com/get-started/get-docker/) and [jq](https://jqlang.org/download/). Check curl, unzip and shasum too. For Kind, add [kind](https://kind.sigs.k8s.io/docs/user/quick-start/) and [kubectl](https://kubernetes.io/docs/tasks/tools/).

```sh
git clone https://github.com/SlimPlanet/PenguinFactory.git
cd PenguinFactory
./scripts/preflight.sh
node --version
uv --version
```

Check for Python 3.14, Node 26 and the Docker engine version. If Docker does not respond, open Docker Desktop or start the engine, then check `docker context show`.

If your network uses a TLS proxy, you can place its public PEM root certificate in `deploy/certificates/workshop.crt` before building Docker or Kind images. Use the certificate provided by your organization. Never copy a private key.
