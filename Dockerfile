FROM python:3.14.10-slim-bookworm AS tick
WORKDIR /app
COPY scripts/tick.py ./scripts/tick.py
USER 10001
ENTRYPOINT ["/usr/local/bin/python", "/app/scripts/tick.py", "http://slimfaas-http:5000", "manager", "penguin-qa"]

FROM node:26.15.0-bookworm-slim AS frontend
WORKDIR /work
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/ .
RUN npm run build

FROM python:3.14.10-slim-bookworm AS python-runtime
COPY deploy/certificates/ /usr/local/share/ca-certificates/
RUN update-ca-certificates && pip install --no-cache-dir uv==0.13.15
ENV SSL_CERT_FILE=/etc/ssl/certs/ca-certificates.crt UV_SYSTEM_CERTS=true
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /app
COPY pyproject.toml uv.lock ./
HEALTHCHECK --interval=3s --timeout=3s --retries=40 \
  CMD python -c "from urllib.request import urlopen; urlopen('http://127.0.0.1:8000/health', timeout=2).close()"

FROM python-runtime AS minilm
RUN uv sync --locked --only-group embeddings --no-python-downloads
COPY settings*.yaml ./
COPY src/penguin_factory/__init__.py src/penguin_factory/settings.py \
     src/penguin_factory/inference.py src/penguin_factory/vector_api.py \
     src/penguin_factory/telemetry.py ./src/penguin_factory/
COPY models/embedding ./models/embedding
USER 10001
ENTRYPOINT ["/app/.venv/bin/uvicorn", "penguin_factory.inference:main", "--factory", "--app-dir", "src", "--host", "0.0.0.0", "--port", "8000"]

FROM python-runtime AS python-base
RUN uv sync --locked --no-dev --no-python-downloads
COPY src ./src
COPY migrations ./migrations
COPY settings*.yaml ./
COPY scripts/tick.py ./scripts/
USER 10001
ENTRYPOINT ["/app/.venv/bin/uvicorn", "penguin_factory.app:main", "--factory", "--app-dir", "src", "--host", "0.0.0.0", "--port", "8000"]

FROM python-base AS developer
USER root
COPY --from=frontend /usr/local/bin/node /usr/local/bin/node
COPY scripts/install-copilot-runtime.sh ./scripts/
COPY models/runtime/ ./models/runtime/
RUN sed -i 's|http://|https://|g' /etc/apt/sources.list.d/debian.sources \
    && apt-get update && apt-get install -y --no-install-recommends git curl perl libatomic1 \
    && rm -rf /var/lib/apt/lists/* \
    && uv sync --locked --group code --no-python-downloads \
    && node --version && .venv/bin/pyright --version \
    && ./scripts/install-copilot-runtime.sh \
    && chown -R 10001:0 .local
ENV PENGUIN_PROFILE=kubernetes PENGUIN__ROLE=developer PENGUIN__DELIVERY__REMOTE_VERIFIER=true \
    PYTHONPATH=/app/src HOME=/tmp PATH=/app/.venv/bin:$PATH
HEALTHCHECK NONE
USER 10001
ENTRYPOINT ["/app/.venv/bin/python", "-m", "penguin_factory.delivery.job"]

FROM python-base AS app
COPY --from=frontend /work/dist ./frontend/dist
