FROM python:3.14.4-slim-bookworm AS tick
WORKDIR /app
COPY scripts/tick.py ./scripts/tick.py
USER 10001
ENTRYPOINT ["/usr/local/bin/python", "/app/scripts/tick.py", "http://slimfaas-http:5000", "manager", "penguin-qa"]

FROM node:22.20.0-bookworm-slim AS frontend
WORKDIR /work
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/ .
RUN npm run build

FROM python:3.14.4-slim-bookworm AS python-base
RUN pip install --no-cache-dir uv==0.9.0
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev --no-python-downloads
COPY src ./src
COPY migrations ./migrations
COPY settings*.yaml ./
COPY scripts/tick.py ./scripts/
USER 10001
HEALTHCHECK --interval=3s --timeout=3s --retries=40 \
  CMD python -c "from urllib.request import urlopen; urlopen('http://127.0.0.1:8000/health', timeout=2).close()"
ENTRYPOINT ["/app/.venv/bin/uvicorn", "penguin_factory.app:main", "--factory", "--app-dir", "src", "--host", "0.0.0.0", "--port", "8000"]

FROM python-base AS embedding
USER root
RUN uv sync --locked --no-dev --group embeddings --no-python-downloads
COPY models/embedding ./models/embedding
USER 10001

FROM python-base AS app
COPY --from=frontend /work/dist ./frontend/dist
