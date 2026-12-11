import asyncio
from collections.abc import Iterable
from typing import Protocol, cast

from ..database import Database
from ..settings import ModelsSettings
from .storage import vector_literal


class EmbeddingModel(Protocol):
    def embed(self, documents: list[str]) -> Iterable[Iterable[float]]: ...


def load_model(settings: ModelsSettings) -> EmbeddingModel:
    from fastembed import TextEmbedding

    if not (settings.embedding_path / "model_optimized.onnx").is_file():
        raise FileNotFoundError("Run scripts/prepare-models.py before starting the embedding worker")
    return cast(EmbeddingModel, TextEmbedding(
        model_name=settings.embedding_name,
        specific_model_path=settings.embedding_path.resolve(),
        local_files_only=True,
        threads=settings.threads,
        providers=["CPUExecutionProvider"],
    ))


class EmbeddingWorker:
    def __init__(self, db: Database, model: EmbeddingModel):
        self.db = db
        self.model = model

    async def embed(self, texts: list[str]) -> list[list[float]]:
        def run() -> list[list[float]]:
            return [[float(value) for value in vector] for vector in self.model.embed(texts)]

        return await asyncio.to_thread(run)

    async def index(self, keys: list[str]) -> int:
        async with self.db.connection() as conn:
            cursor = await conn.execute(
                """SELECT digest, content FROM embeddings
                   WHERE digest = ANY(%s) AND embedding IS NULL ORDER BY digest FOR UPDATE""",
                (keys,),
            )
            rows = await cursor.fetchall()
            if not rows:
                return 0
            values = await self.embed([row["content"] for row in rows])
            for row, vector in zip(rows, values, strict=True):
                await conn.execute(
                    "UPDATE embeddings SET embedding = %s::vector WHERE digest = %s",
                    (vector_literal(vector), row["digest"]),
                )
            return len(rows)
