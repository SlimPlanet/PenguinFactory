import asyncio
import os
import ssl
from collections.abc import AsyncGenerator, AsyncIterator
from contextlib import AsyncExitStack, asynccontextmanager
from pathlib import Path
from typing import Annotated, Any
from uuid import UUID

import httpx
import httpx2
import truststore
from fasta2a.pydantic_ai import agent_to_a2a  # pyright: ignore[reportMissingTypeStubs]
from fastapi import BackgroundTasks, FastAPI, File, HTTPException, Request, UploadFile
from fastapi.responses import Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from psycopg.types.json import Jsonb
from pydantic import BaseModel, Field
from pydantic_ai.ui.ag_ui import AGUIAdapter
from pydantic_ai.usage import UsageLimits
from starlette.middleware.base import RequestResponseEndpoint

from . import telemetry
from .agents.a2a import Peer, TaskStorage
from .agents.collaboration import Review, review_app, skill
from .agents.models import (
    Embedding,
    Library,
    assistant,
    developer_reviewer,
    product_owner,
    quality_reviewer,
    tool_server,
)
from .database import Database
from .delivery.coordination import Coordination
from .delivery.domain import Specification, State
from .delivery.github import GitHub
from .delivery.runs import Development
from .delivery.storage import ConcurrentUpdate, Ledger
from .gateway import Gateway, Outbox
from .knowledge.embeddings import Embeddings, index
from .knowledge.storage import Document, Fragment, Knowledge
from .settings import AppSettings, load_settings


class Search(BaseModel):
    text: Annotated[str, Field(min_length=1, max_length=1000)]


class Need(BaseModel):
    idempotency_key: UUID
    title: Annotated[str, Field(min_length=3, max_length=150)]
    body: Annotated[str, Field(min_length=5, max_length=4000)]


class DocumentJob(BaseModel):
    document_id: UUID


class EmbeddingJob(BaseModel):
    digests: Annotated[list[str], Field(min_length=1, max_length=100)]


class RunControl(BaseModel):
    run_id: UUID | None = None


def create_app(settings: AppSettings, path: str) -> FastAPI:
    database = Database(settings.database)
    tracer = telemetry.provider(settings)
    trust = truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    client = httpx.AsyncClient(timeout=settings.gateway.timeout, verify=trust)
    model_client = httpx2.AsyncClient(timeout=settings.gateway.timeout)
    delegation_client = httpx.AsyncClient(timeout=settings.gateway.timeout)
    telemetry.instrument(client, tracer)
    telemetry.instrument(delegation_client, tracer)
    review_client = httpx.AsyncClient(timeout=settings.gateway.timeout)
    telemetry.instrument(review_client, tracer)
    gateway = Gateway(settings.gateway, client)
    github = GitHub(client, settings.github)
    ledger = Ledger(database)
    development = Development(ledger, github, gateway)
    knowledge = Knowledge(database, gateway, settings.knowledge)
    inference = Embeddings(gateway, settings.models.embedding_name)
    library = Library(knowledge, inference)
    outbox = Outbox(database, gateway, settings.delivery)
    delegation_url = f"{settings.gateway.base_url}/function/penguin-po/a2a"
    review_url = f"{settings.gateway.base_url}/function/penguin-dev/a2a"
    owner = Peer(delegation_url, delegation_client, "specification", Specification)
    reviewer = Peer(review_url, review_client, "review", Review)
    coordination = Coordination(github, ledger, owner, reviewer, library, settings.delivery)
    mcp = tool_server(library, github, gateway).http_app(path="/mcp", stateless_http=True) if (
        settings.role == "api"
    ) else None
    a2a = None
    if settings.role == "po":
        a2a = agent_to_a2a(
            product_owner(settings, model_client, tracer),
            storage=TaskStorage(database), url=delegation_url + "/",
            name="Penguin PO", description="Prepare and refine a specification for human review",
            skills=[skill("specification", "Specify a calculator feature and answer developer questions")],
        )
    elif settings.role == "reviewer":
        a2a = review_app(
            review_url, TaskStorage(database, "review"), owner,
            developer_reviewer(settings, model_client, tracer),
        )
    elif settings.role == "qa":
        a2a = agent_to_a2a(
            quality_reviewer(settings, model_client, tracer),
            storage=TaskStorage(database, "repair"),
            url=f"{settings.gateway.base_url}/function/penguin-qa/a2a/",
            name="Penguin QA", description="Request a correction after a failed verification",
            skills=[skill("repair", "Diagnose a failed candidate against approved examples")],
        )

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncGenerator[None]:
        async with AsyncExitStack() as stack:
            stack.callback(tracer.shutdown)
            await stack.enter_async_context(client)
            await stack.enter_async_context(model_client)
            await stack.enter_async_context(delegation_client)
            await stack.enter_async_context(review_client)
            await database.pool.open(wait=True)
            stack.push_async_callback(database.pool.close)
            if settings.role == "api":
                root = Path(__file__).resolve().parents[2]
                await database.migrate(root / "migrations")
            if mcp is not None:
                await stack.enter_async_context(mcp.router.lifespan_context(mcp))
            if a2a is not None:
                await stack.enter_async_context(a2a.router.lifespan_context(a2a))
            yield

    app = FastAPI(title=f"Penguin Factory / {settings.role}", lifespan=lifespan)
    FastAPIInstrumentor.instrument_app(app, tracer_provider=tracer, excluded_urls="/health")

    @app.get("/health")
    async def health() -> dict[str, str]:
        return {"status": "ok", "role": settings.role}

    @app.exception_handler(httpx.HTTPError)
    async def upstream_error(_: Request, error: httpx.HTTPError) -> Response:
        return Response(f"An upstream service reported {type(error).__name__}", status_code=502)

    if settings.role == "api":
        assert mcp is not None
        app.mount("/tools", mcp)

        @app.get("/api/config")
        async def config() -> dict[str, str | bool]:
            return {
                "dashboard": settings.gateway.dashboard_url, "workshop": settings.web.workshop_url,
                "jaeger": settings.web.jaeger_url, "mlflow": settings.web.mlflow_url,
                "grafana": settings.web.grafana_url, "github": github.configured,
                "developer": settings.delivery.developer_enabled,
                "repository": f"https://github.com/{settings.github.repository}",
            }

        @app.get("/api/infrastructure")
        async def infrastructure() -> list[dict[str, Any]]:
            return await gateway.status()

        listeners: set[asyncio.Event] = set()

        @app.post("/card", status_code=204)
        async def changed(request: Request) -> Response:
            if request.headers.get("SlimFaas-Stream-Name") != "penguin-activity":
                raise HTTPException(400, "Expected a SlimFaas Stream delivery")
            for listener in listeners:
                listener.set()
            return Response(status_code=204)

        @app.get("/api/activity/live")
        async def live_activity() -> StreamingResponse:
            async def signals() -> AsyncIterator[str]:
                pending = asyncio.Event()
                listeners.add(pending)
                try:
                    yield ": connected\n\n"
                    while True:
                        try:
                            await asyncio.wait_for(pending.wait(), timeout=15)
                        except TimeoutError:
                            yield ": heartbeat\n\n"
                        else:
                            pending.clear()
                            yield "data: refresh\n\n"
                finally:
                    listeners.discard(pending)
            return StreamingResponse(signals(), media_type="text/event-stream")

        @app.get("/api/activity")
        async def activity() -> dict[str, Any]:
            async with database.connection() as conn:
                events = await conn.execute("SELECT * FROM card_events ORDER BY id DESC LIMIT 50")
                queue = await conn.execute(
                    """SELECT worker, count(*) FILTER (WHERE sent_at IS NULL) AS pending,
                              count(*) FILTER (WHERE sent_at IS NOT NULL) AS accepted,
                              count(*) FILTER (WHERE last_error IS NOT NULL) AS errors
                       FROM outbox GROUP BY worker ORDER BY worker"""
                )
                return {"events": await events.fetchall(), "queue": await queue.fetchall()}

        @app.get("/api/documents")
        async def documents() -> list[Document]:
            return await knowledge.documents()

        @app.post("/api/documents", status_code=202)
        async def upload(file: Annotated[UploadFile, File()]) -> Document:
            try:
                return await knowledge.accept(
                    file.filename or "", await file.read(settings.knowledge.max_upload_bytes + 1)
                )
            except ValueError as error:
                raise HTTPException(422, str(error)) from error
            finally:
                await file.close()

        @app.get("/api/documents/{key}/fragments")
        async def fragments(key: UUID) -> list[Fragment]:
            return await knowledge.fragments(key)

        @app.delete("/api/documents/{key}", status_code=204)
        async def delete(key: UUID) -> Response:
            if not await knowledge.delete(key):
                raise HTTPException(404, "Document not found")
            return Response(status_code=204)

        @app.post("/api/search")
        async def search(query: Search) -> list[Fragment]:
            return await library.search(query.text)

        @app.get("/api/board")
        async def board() -> list[dict[str, Any]]:
            if not github.configured:
                return []
            _, items = await github.board()
            result: list[dict[str, Any]] = []
            for item in items:
                local = await ledger.get(item.id)
                specification = local.spec.issue_body(item.content.brief) if local and local.spec else None
                result.append({**item.model_dump(mode="json"),
                               "runs": await ledger.history(item.id) if local else [],
                               "specification": specification,
                               "execution": local.model_dump(mode="json") if local else None})
            return result

        @app.post("/api/needs", status_code=201)
        async def new_need(need: Need) -> dict[str, int]:
            if not github.configured:
                raise HTTPException(503, "Configure the workshop GitHub Project")
            try:
                number = await ledger.create_need(github, need.idempotency_key, need.title, need.body)
            except ConcurrentUpdate as error:
                raise HTTPException(409, str(error)) from error
            return {"issue": number}

        @app.get("/api/board/{item_id}/pull")
        async def board_pull(item_id: str) -> dict[str, str]:
            card = await ledger.get(item_id)
            if not github.configured or card is None or card.pull_number is None:
                raise HTTPException(404, "No GitHub pull request for this card")
            pull = await github.pull(card.pull_number)
            return {"url": pull.html_url, "head_sha": str(pull.head["sha"])}

        @app.post("/api/board/{item_id}/approve")
        async def approve(item_id: str) -> dict[str, str]:
            if not github.configured:
                raise HTTPException(503, "Configure the workshop GitHub Project")
            field, items = await github.board()
            item = next((entry for entry in items if entry.id == item_id), None)
            card = await ledger.get(item_id)
            if (not item or not card or item.status != State.TO_REVIEW or card.state != State.TO_REVIEW
                    or not card.spec or not card.spec.ready()):
                raise HTTPException(409, "This specification cannot be approved")
            if not await github.specification_matches(item.content, card.spec):
                raise HTTPException(409, "The GitHub specification changed since it was generated")
            await github.move(field, item_id, State.READY)
            return {"status": State.READY}

        async def change_run(item_id: str, action: str, control: RunControl) -> Response:
            if not github.configured or not settings.delivery.developer_enabled:
                raise HTTPException(503, "Configure the developer and verifier first")
            try:
                await development.control(item_id, action, control.run_id)
            except (ValueError, ConcurrentUpdate) as error:
                raise HTTPException(409, str(error)) from error
            return Response(status_code=204)

        @app.post("/api/board/{item_id}/stop")
        async def stop(item_id: str, control: RunControl) -> Response:
            return await change_run(item_id, "stop", control)

        @app.post("/api/board/{item_id}/retry")
        async def retry(item_id: str, control: RunControl) -> Response:
            return await change_run(item_id, "retry", control)

        @app.get("/api/tasks")
        async def tasks() -> list[dict[str, Any]]:
            async with database.connection() as conn:
                rows = await conn.execute(
                    "SELECT payload FROM a2a_tasks ORDER BY payload->'status'->>'timestamp' DESC LIMIT 30"
                )
                return [dict(row["payload"]) for row in await rows.fetchall()]

        @app.post("/api/chat")
        async def proxy_chat(request: Request) -> StreamingResponse:
            body = await request.body()
            if len(body) > 65536:
                raise HTTPException(413, "Conversation payload exceeded 64 KiB")
            outbound = client.build_request(
                "POST", f"{settings.gateway.base_url}/function/assistant/chat", content=body,
                headers={"Content-Type": "application/json", "Accept": "text/event-stream"},
            )
            response = await client.send(outbound, stream=True)
            try:
                response.raise_for_status()
            except httpx.HTTPError:
                await response.aclose()
                raise

            async def stream() -> AsyncIterator[bytes]:
                try:
                    async for block in response.aiter_bytes():
                        yield block
                finally:
                    await response.aclose()

            return StreamingResponse(stream(), media_type="text/event-stream",
                                     headers={"Cache-Control": "no-cache"})

        if settings.web.directory.is_dir():
            app.mount("/", StaticFiles(directory=settings.web.directory, html=True), name="frontend")

    elif settings.role == "knowledge":
        @app.post("/parse")
        async def parse(job: DocumentJob) -> dict[str, str]:
            await knowledge.parse(job.document_id)
            return {"document_id": str(job.document_id)}

    elif settings.role == "embedding":
        @app.post("/embed")
        async def embed(query: Search) -> Embedding:
            return Embedding(vector=(await inference.embed([query.text]))[0])

        @app.post("/index")
        async def index_batch(job: EmbeddingJob) -> dict[str, int]:
            return {"indexed": await index(database, inference, job.digests)}

    elif settings.role == "assistant":
        agent = assistant(settings, model_client, tracer)

        @app.post("/chat")
        async def chat(request: Request) -> StreamingResponse:
            adapter = await AGUIAdapter[object, str].from_request(
                request, agent=agent, allowed_file_url_schemes=frozenset(),
                allow_uploaded_files=False,
            )
            data = adapter.run_input
            if data.tools:
                raise HTTPException(400, "Client tools are disabled")
            async with database.connection() as conn:
                cursor = await conn.execute(
                    """INSERT INTO conversations (thread_id,run_id,input) VALUES (%s,%s,%s)
                       ON CONFLICT DO NOTHING""",
                    (data.thread_id, data.run_id, Jsonb(data.model_dump(mode="json"))),
                )
                if cursor.rowcount == 0:
                    raise HTTPException(409, "This run ID already exists")

            async def record() -> AsyncIterator[str]:
                events: list[dict[str, Any]] = []
                try:
                    stream = adapter.run_stream(
                        usage_limits=UsageLimits(
                            request_limit=settings.models.tool_budget + 1,
                            tool_calls_limit=settings.models.tool_budget,
                        ),
                        timeout=settings.gateway.timeout,
                    )
                    async for event in stream:
                        events.append(event.model_dump(mode="json", by_alias=True))
                        async for encoded in adapter.encode_stream(_one(event)):
                            yield encoded
                finally:
                    async with database.connection() as conn:
                        await conn.execute(
                            """UPDATE conversations SET events = %s, finished_at = now()
                               WHERE thread_id = %s AND run_id = %s""",
                            (Jsonb(events), data.thread_id, data.run_id),
                        )

            return StreamingResponse(record(), media_type="text/event-stream")

    if a2a is not None:

        @app.middleware("http")
        async def a2a_transport(request: Request, call_next: RequestResponseEndpoint) -> Response:
            # SlimFaaS normalizes the trailing slash before forwarding to the mounted SDK.
            if request.scope["path"] == "/a2a":
                request.scope["path"] = "/a2a/"
                request.scope["raw_path"] = b"/a2a/"
            if request.method == "POST" and request.scope["path"] == "/a2a/":
                content = await request.body()
                if len(content) > 65536:
                    return Response("A2A payload exceeded 64 KiB", status_code=413)
                try:
                    data: dict[str, Any] = await request.json()
                    message: dict[str, Any] = data.get("params", {}).get("message", {})
                    parts: list[dict[str, Any]] = message.get("parts", [])
                    if any(not isinstance(part.get("text"), str) for part in parts):
                        return Response("This agent accepts text parts", status_code=422)
                except (AttributeError, TypeError, ValueError):
                    return Response("Malformed A2A message", status_code=400)
            return await call_next(request)

        app.mount("/a2a", a2a)

    if settings.role == "manager":
        @app.post("/tick")
        async def tick(background: BackgroundTasks) -> dict[str, int]:
            jobs = await outbox.dispatch()
            if not github.configured:
                return {"dispatched": jobs}
            background.add_task(outbox.dispatch, github.notify_activity)
            queued = await coordination.dispatch()
            if settings.delivery.developer_enabled:
                await development.reconcile()
            return {"dispatched": jobs, "specified": await coordination.specify(), "queued": queued}

    elif settings.role == "qa":
        @app.post("/tick")
        async def qa() -> dict[str, int]:
            return {"reviewed": await coordination.qa() if github.configured else 0}

    return app


async def _one[T](event: T) -> AsyncIterator[T]:
    yield event


def main() -> FastAPI:
    settings = load_settings()
    return create_app(settings, os.defpath if "PATH" not in os.environ else os.environ["PATH"])
