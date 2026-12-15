"""Stateless FastEmbed service. Only the local ONNX bundle is needed."""
from collections.abc import AsyncGenerator, Iterable
from contextlib import asynccontextmanager
from typing import Protocol, cast

from fastapi import FastAPI, HTTPException
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.sdk.trace import TracerProvider

from . import telemetry
from .settings import load_settings
from .vector_api import VectorEntry, VectorRequest, VectorResponse


class EmbeddingModel(Protocol):
    def embed(self, documents: list[str]) -> Iterable[Iterable[float]]: ...


def create_app(model: EmbeddingModel, name: str, tracer: TracerProvider | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncGenerator[None]:
        try:
            yield
        finally:
            if tracer:
                tracer.shutdown()

    app = FastAPI(title="MiniLM inference", lifespan=lifespan)
    if tracer:
        FastAPIInstrumentor.instrument_app(app, tracer_provider=tracer, excluded_urls="/health")

    @app.get("/health")
    async def health() -> dict[str, str]:
        return {"status": "ok", "model": name}

    @app.post("/v1/embeddings")
    def embeddings(request: VectorRequest) -> VectorResponse:
        if request.model != name:
            raise HTTPException(422, "Unknown embedding model")
        texts = [request.input] if isinstance(request.input, str) else request.input
        if sum(map(len, texts)) > 1_000_000:
            raise HTTPException(413, "Embedding batch too large")
        vectors = model.embed(texts)
        return VectorResponse(model=name, data=[
            VectorEntry(index=index, embedding=list(vector))
            for index, vector in zip(range(len(texts)), vectors, strict=True)
        ])

    return app


def main() -> FastAPI:
    from fastembed import TextEmbedding

    config = load_settings()
    settings = config.models
    directory = settings.embedding_path.resolve()
    if not (directory / "model_optimized.onnx").is_file():
        raise FileNotFoundError("Run scripts/prepare-models.py before starting MiniLM")
    tracer = telemetry.provider(config, service="minilm")
    with tracer.get_tracer(__name__).start_as_current_span("embedding cold start"):
        model = TextEmbedding(
            model_name=settings.embedding_name, specific_model_path=directory, local_files_only=True,
            threads=settings.threads, providers=["CPUExecutionProvider"],
        )
    return create_app(cast(EmbeddingModel, model), settings.embedding_name, tracer)
