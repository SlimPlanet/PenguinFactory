from ..database import Database
from ..gateway import Gateway
from ..vector_api import VectorResponse
from .storage import vector_literal


class Embeddings:
    def __init__(self, gateway: Gateway, name: str):
        self.gateway = gateway
        self.name = name

    async def embed(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        response = await self.gateway.call("minilm", "v1/embeddings", {"input": texts, "model": self.name})
        result = VectorResponse.model_validate_json(response.content)
        ordered = sorted(result.data, key=lambda item: item.index)
        if result.model != self.name or [item.index for item in ordered] != list(range(len(texts))):
            raise ValueError("Invalid embedding model or batch indices")
        return [item.embedding for item in ordered]


async def index(db: Database, inference: Embeddings, keys: list[str]) -> int:
    # No database locks or pool slots held while a cold inference replica starts.
    async with db.connection() as conn:
        rows = await (await conn.execute(
            """SELECT digest, content FROM embeddings
               WHERE digest = ANY(%s) AND embedding IS NULL ORDER BY digest""",
            (keys,),
        )).fetchall()
    if not rows:
        return 0
    values = await inference.embed([row["content"] for row in rows])
    updated = 0
    async with db.connection() as conn:
        for row, vector in zip(rows, values, strict=True):
            result = await conn.execute(
                "UPDATE embeddings SET embedding = %s::vector WHERE digest = %s AND embedding IS NULL",
                (vector_literal(vector), row["digest"]),
            )
            updated += result.rowcount
    return updated
