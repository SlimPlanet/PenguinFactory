from datetime import UTC, datetime
from uuid import uuid4

import httpx
from fasta2a.client import A2AClient  # pyright: ignore[reportMissingTypeStubs]
from fasta2a.schema import (  # pyright: ignore[reportMissingTypeStubs]
    Artifact,
    Message,
    Task,
    TaskState,
    agent_card_ta,
)
from fasta2a.storage import Storage  # pyright: ignore[reportMissingTypeStubs]
from psycopg.types.json import Jsonb
from pydantic import TypeAdapter
from pydantic_ai.messages import ModelMessage, ModelMessagesTypeAdapter

from ..database import Database
from ..delivery.domain import Specification

TASK = TypeAdapter(Task)


class TaskStorage(Storage[list[ModelMessage]]):
    def __init__(self, db: Database):
        self.db = db

    async def load_task(self, task_id: str, history_length: int | None = None) -> Task | None:
        async with self.db.connection() as conn:
            row = await (await conn.execute(
                "SELECT payload FROM a2a_tasks WHERE id = %s", (task_id,)
            )).fetchone()
        if row is None:
            return None
        task = TASK.validate_python(row["payload"], by_name=True)
        if history_length is not None and "history" in task:
            task["history"] = task["history"][-history_length:] if history_length else []
        return task

    async def submit_task(self, context_id: str, message: Message) -> Task:
        task_id = str(uuid4())
        task = Task(
            id=task_id, context_id=context_id,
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
            if row is None:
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

    async def load_context(self, context_id: str) -> list[ModelMessage] | None:
        async with self.db.connection() as conn:
            row = await (await conn.execute(
                "SELECT payload FROM a2a_contexts WHERE id = %s", (context_id,)
            )).fetchone()
        return ModelMessagesTypeAdapter.validate_python(row["payload"]) if row else None

    async def update_context(self, context_id: str, context: list[ModelMessage]) -> None:
        async with self.db.connection() as conn:
            await conn.execute(
                """INSERT INTO a2a_contexts (id,payload) VALUES (%s,%s)
                   ON CONFLICT (id) DO UPDATE SET payload = excluded.payload""",
                (context_id, Jsonb(ModelMessagesTypeAdapter.dump_python(context, mode="json"))),
            )


class A2ASpecifier:
    def __init__(self, url: str, client: httpx.AsyncClient):
        self.url = url
        self.client = client

    async def submit(self, brief: str) -> str:
        discovery = await self.client.get(f"{self.url}/.well-known/agent-card.json")
        discovery.raise_for_status()
        card = agent_card_ta.validate_json(discovery.content)
        if "specification" not in {skill["id"] for skill in card["skills"]}:
            raise RuntimeError("The A2A endpoint did not advertise specification")
        client = A2AClient(agent=card, http_client=self.client)
        task_id = None
        async for message in client.stream_message(
            {"role": "user", "message_id": str(uuid4()), "parts": [{"text": brief}]},
            configuration={"accepted_output_modes": ["application/json"]},
        ):
            if "result" not in message:
                raise RuntimeError("Specification delegation returned an A2A error")
            event = message["result"]
            if "task" in event:
                task_id = event["task"]["id"]
            elif "status_update" in event:
                task_id = event["status_update"]["task_id"]
            elif "artifact_update" in event:
                task_id = event["artifact_update"]["task_id"]
        if task_id is None:
            raise RuntimeError("Specification delegation did not return an A2A task")
        return task_id

    async def result(self, key: str) -> Specification | None:
        client = A2AClient(agent=f"{self.url}/", http_client=self.client)
        response = await client.get_task(key)
        if "result" not in response:
            raise RuntimeError("A2A task could not be retrieved")
        task = response["result"]
        match task["status"]["state"]:
            case "submitted" | "working":
                return None
            case "completed":
                for artifact in task.get("artifacts", []):
                    for part in artifact["parts"]:
                        if "data" in part:
                            return Specification.model_validate(part["data"]["result"])
                raise RuntimeError("A2A task returned no structured artifact")
            case _:
                raise RuntimeError("Specification agent returned a terminal failure")
