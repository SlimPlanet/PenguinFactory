from pathlib import Path
from uuid import uuid4

import httpx
import httpx2
import pytest
from fastapi.testclient import TestClient
from pydantic_ai import Agent

from penguin_factory.agents.models import model
from penguin_factory.database import Database
from penguin_factory.gateway import Gateway
from penguin_factory.inference import create_app
from penguin_factory.knowledge.embeddings import Embeddings, index
from penguin_factory.settings import load_settings

MODEL = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"


async def test_chat_recovers_when_llm_scales_down_before_streaming() -> None:
    attempts = 0

    def respond(request: httpx2.Request) -> httpx2.Response:
        nonlocal attempts
        assert request.url.path.endswith("/chat/completions")
        attempts += 1
        if attempts == 1:
            return httpx2.Response(503)
        return httpx2.Response(200, headers={"content-type": "text/event-stream"}, text=(
            'data: {"id":"chatcmpl-1","object":"chat.completion.chunk","created":1,"model":"qwen",'
            '"choices":[{"index":0,"delta":{"role":"assistant","content":"ready"},"finish_reason":"stop"}]}\n\n'
            'data: [DONE]\n\n'
        ))

    async with httpx2.AsyncClient(transport=httpx2.MockTransport(respond)) as http:
        agent = Agent(model(load_settings(), http))
        async with agent.run_stream("Are you ready?") as result:
            assert await result.get_output() == "ready"
        assert attempts == 2


class Model:
    def embed(self, documents: list[str]) -> list[list[float]]:
        return [[float(len(text))] * 384 for text in documents]


def test_model_accepts_queries_and_batches_without_database() -> None:
    with TestClient(create_app(Model(), MODEL)) as client:
        for texts in ("one", ["one", "four"]):
            result = client.post("/v1/embeddings", json={"model": MODEL, "input": texts})
            assert result.status_code == 200
            assert result.json()["data"][0]["embedding"] == [3.0] * 384
        for invalid in ("", [], ["a"] * 101):
            assert client.post("/v1/embeddings", json={"model": MODEL, "input": invalid}).status_code == 422
        assert client.post("/v1/embeddings", json={"model": "other", "input": "test"}).status_code == 422


@pytest.mark.parametrize(("name", "indices", "size"), [
    ("other", [0, 1], 384), (MODEL, [0], 384), (MODEL, [0, 0], 384), (MODEL, [0, 1], 383),
    (MODEL, [1, 0], 384),
])
async def test_batch_contract(name: str, indices: list[int], size: int) -> None:
    def respond(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/function/minilm/v1/embeddings"
        return httpx.Response(200, json={"model": name, "data": [
            {"index": i, "embedding": [float(i)] * size} for i in indices
        ]})

    async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as http:
        inference = Embeddings(Gateway(load_settings().gateway, http), MODEL)
        if indices == [1, 0]:
            assert await inference.embed(["one", "two"]) == [[0.0] * 384, [1.0] * 384]
        else:
            with pytest.raises(ValueError):
                await inference.embed(["one", "two"])


@pytest.mark.integration
async def test_replay_does_not_reload_completed_vectors() -> None:
    settings = load_settings()
    db = Database(settings.database.model_copy(update={"pool_size": 1}))
    keys = sorted([str(uuid4()), str(uuid4())])
    calls = 0

    async def respond(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        # The only connection must be free while MiniLM is working.
        async with db.pool.connection(timeout=1) as conn:
            await conn.execute("SELECT 1")
        return httpx.Response(200, json={"model": MODEL, "data": [
            {"index": i, "embedding": [float(i + 1)] * 384} for i in range(2)
        ]})

    async with db.pool, httpx.AsyncClient(transport=httpx.MockTransport(respond)) as http:
        await db.migrate(Path("migrations"))
        inference = Embeddings(Gateway(settings.gateway, http), MODEL)
        try:
            async with db.connection() as conn:
                for key in keys:
                    await conn.execute("INSERT INTO embeddings (digest, content) VALUES (%s, %s)", (key, key))
            assert await index(db, inference, keys[::-1]) == 2
            assert await index(db, inference, keys) == 0
            assert calls == 1
        finally:
            async with db.connection() as conn:
                await conn.execute("DELETE FROM embeddings WHERE digest = ANY(%s)", (keys,))
