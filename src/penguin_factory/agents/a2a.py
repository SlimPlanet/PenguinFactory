import asyncio
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import httpx
from fasta2a.client import A2AClient, UnexpectedResponseError  # pyright: ignore[reportMissingTypeStubs]
from fasta2a.schema import (  # pyright: ignore[reportMissingTypeStubs]
    Artifact,
    Message,
    Task,
    TaskState,
    agent_card_ta,
)
from fasta2a.storage import Storage  # pyright: ignore[reportMissingTypeStubs]
from psycopg.types.json import Jsonb
from pydantic import BaseModel, TypeAdapter
from pydantic_ai.messages import ModelMessage, ModelMessagesTypeAdapter

from ..database import Database

TASK = TypeAdapter(Task)


class TaskStorage(Storage[list[ModelMessage]]):
    def __init__(self, db: Database, skill: str = "specification"):
        self.db = db
        self.skill = skill

    async def load_task(self, task_id: str, history_length: int | None = None) -> Task | None:
        async with self.db.connection() as conn:
            row = await (await conn.execute(
                "SELECT payload FROM a2a_tasks WHERE id = %s", (task_id,)
            )).fetchone()
        if row is None or row["payload"].get("metadata", {}).get("skill", "specification") != self.skill:
            return None
        task = TASK.validate_python(row["payload"], by_name=True)
        if history_length is not None and "history" in task:
            task["history"] = task["history"][-history_length:] if history_length else []
        return task

    async def submit_task(self, context_id: str, message: Message) -> Task:
        task_id = str(uuid4())
        task = Task(
            id=task_id, context_id=context_id, metadata={"skill": self.skill},
            status={"state": "submitted", "timestamp": datetime.now(UTC).isoformat()},
            history=[{**message, "task_id": task_id, "context_id": context_id}],
        )
        async with self.db.connection() as conn:
            await conn.execute("INSERT INTO a2a_tasks (id, payload) VALUES (%s, %s)",
                               (task_id, Jsonb(task)))
        return task

    async def update_task(
        self, task_id: str, state: TaskState, new_artifacts: list[Artifact] | None = None,
        new_messages: list[Message] | None = None,
    ) -> Task:
        async with self.db.connection() as conn:
            row = await (await conn.execute(
                "SELECT payload FROM a2a_tasks WHERE id = %s FOR UPDATE", (task_id,)
            )).fetchone()
            if row is None or row["payload"].get("metadata", {}).get("skill", "specification") != self.skill:
                raise KeyError(task_id)
            task = TASK.validate_python(row["payload"], by_name=True)
            task["status"] = {"state": state, "timestamp": datetime.now(UTC).isoformat()}
            if new_artifacts:
                task["artifacts"] = [*task.get("artifacts", []), *new_artifacts]
            if new_messages:
                task["history"] = [
                    *task.get("history", []),
                    *[{**msg, "task_id": task_id, "context_id": task["context_id"]} for msg in new_messages],
                ]
            await conn.execute("UPDATE a2a_tasks SET payload = %s WHERE id = %s",
                               (Jsonb(task), task_id))
            return task

    def _context_key(self, context_id: str) -> str:
        # Keep legacy PO conversations while isolating the other agents' model histories.
        if self.skill == "specification" and "/" not in context_id:
            return context_id
        return f"{self.skill}/{context_id}"

    async def load_context(self, context_id: str) -> list[ModelMessage] | None:
        async with self.db.connection() as conn:
            row = await (await conn.execute(
                "SELECT payload FROM a2a_contexts WHERE id = %s", (self._context_key(context_id),)
            )).fetchone()
        return ModelMessagesTypeAdapter.validate_python(row["payload"]) if row else None

    async def update_context(self, context_id: str, context: list[ModelMessage]) -> None:
        async with self.db.connection() as conn:
            await conn.execute(
                """INSERT INTO a2a_contexts (id,payload) VALUES (%s,%s)
                   ON CONFLICT (id) DO UPDATE SET payload = excluded.payload""",
                (self._context_key(context_id),
                 Jsonb(ModelMessagesTypeAdapter.dump_python(context, mode="json"))),
            )


class Peer[T: BaseModel]:
    """Typed FastA2A client. Each peer owns its HTTP client because the SDK sets base_url."""

    def __init__(self, url: str, client: httpx.AsyncClient, skill: str, output: type[T]):
        self.url = url.rstrip("/")
        self.client = client
        self.skill = skill
        self.output = output
        self.agent = A2AClient(agent=f"{self.url}/", http_client=client)

    async def _read[R](self, read: Callable[[], Awaitable[R]]) -> R:
        # A replica can be retiring at the time SlimFaas routes a read. Never replay a submission.
        for delay in (1, 2, 4):
            try:
                return await read()
            except httpx.HTTPStatusError as error:
                if error.response.status_code not in (502, 503):
                    raise
            except UnexpectedResponseError as error:
                if error.status_code not in (502, 503):
                    raise
            except (httpx.ConnectError, httpx.RemoteProtocolError):
                pass
            await asyncio.sleep(delay)
        return await read()

    async def submit(
        self, text: str, *, sender: str, context: str | None = None,
        on_receipt: Callable[[str], Awaitable[None]] | None = None,
    ) -> str:
        async def discover() -> httpx.Response:
            response = await self.client.get(f"{self.url}/.well-known/agent-card.json")
            response.raise_for_status()
            return response

        discovery = await self._read(discover)
        card = agent_card_ta.validate_json(discovery.content)
        if self.skill not in {skill["id"] for skill in card["skills"]}:
            raise RuntimeError(f"Missing A2A skill {self.skill}")
        request = Message(role="user", message_id=str(uuid4()), parts=[{"text": text}],
                          metadata={"sender": sender})
        if context:
            request["context_id"] = context
        task_id = None
        async for message in self.agent.stream_message(
            request, configuration={"accepted_output_modes": ["application/json"]},
        ):
            if "result" not in message:
                raise RuntimeError(f"A2A delegation to {self.skill} failed")
            event = message["result"]
            if "task" in event:
                receipt = event["task"]
                if context and receipt["context_id"] != context:
                    raise ValueError("Mismatched A2A context")
                if task_id and receipt["id"] != task_id:
                    raise ValueError("Unexpected second A2A task")
                if task_id is None and on_receipt:
                    # Save the first SSE event before any long-running model call finishes.
                    await on_receipt(receipt["id"])
                task_id = receipt["id"]
        if not task_id:
            raise RuntimeError("Missing A2A task receipt")
        return task_id

    async def result(self, key: str) -> tuple[str, T] | None:
        try:
            response = await self._read(lambda: self.agent.get_task(key))
        except UnexpectedResponseError as error:
            raise RuntimeError("A2A task could not be retrieved") from error
        if "result" not in response or response["result"]["id"] != key:
            raise RuntimeError("Mismatched A2A task receipt")
        task = response["result"]
        match task["status"]["state"]:
            case "submitted" | "working":
                # A killed local broker cannot resume its in-flight model calls.
                stamp = task["status"].get("timestamp")
                if stamp and datetime.now(UTC) - datetime.fromisoformat(stamp) > timedelta(minutes=15):
                    raise RuntimeError("A2A task expired")
                return None
            case "completed":
                for artifact in task.get("artifacts", []):
                    for part in artifact["parts"]:
                        data = part.get("data")
                        if isinstance(data, dict) and "result" in data:
                            return task["context_id"], self.output.model_validate(data["result"])
                raise RuntimeError("A2A task returned no structured artifact")
            case _:
                details = [
                    part["text"] for message in task.get("history", []) if message.get("role") == "agent"
                    for part in message["parts"] if "text" in part
                ]
                detail = f" ({details[-1][:160]})" if details and self.skill == "review" else ""
                raise RuntimeError(f"A2A task for {self.skill} failed{detail}")
