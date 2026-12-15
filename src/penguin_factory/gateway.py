import asyncio
from collections.abc import Awaitable, Callable
from typing import Any
from uuid import UUID, uuid4

import httpx
from psycopg.types.json import Jsonb
from pydantic import BaseModel

from .database import Connection, Database
from .settings import DeliverySettings, GatewaySettings
from .telemetry import current_traceparent, from_traceparent


class Gateway:
    def __init__(self, settings: GatewaySettings, client: httpx.AsyncClient):
        self.settings = settings
        self.client = client

    async def enqueue(self, function: str, route: str, body: dict[str, Any]) -> None:
        url = f"{self.settings.base_url}/async-function/{function}/{route}"
        headers: dict[str, str] = {}
        if parent := current_traceparent():
            headers["traceparent"] = parent
        result = await self.client.post(
            url, json=body, headers=headers, timeout=self.settings.enqueue_timeout,
        )
        result.raise_for_status()
        if result.status_code != 202:
            raise RuntimeError("SlimFaaS queue did not return 202")

    async def submit_code(self, run_id: UUID, repository: str, branch: str) -> str:
        response = await self.client.post(
            f"{self.settings.base_url}/job/penguin-developer",
            json={"Args": [str(run_id), repository, branch]}, timeout=self.settings.enqueue_timeout,
        )
        response.raise_for_status()
        if response.status_code != 202 or not response.json().get("Id"):
            raise RuntimeError("Missing SlimFaas Job receipt")
        return str(response.json()["Id"])

    async def stop_code(self, job_id: str) -> None:
        response = await self.client.delete(f"{self.settings.base_url}/job/penguin-developer/{job_id}")
        if response.status_code != 404:
            response.raise_for_status()

    async def code_status(self) -> dict[str, str]:
        response = await self.client.get(f"{self.settings.base_url}/job/penguin-developer")
        response.raise_for_status()
        return {str(entry["Id"]): entry["Status"] for entry in response.json()}

    async def publish(self, stream: str, route: str, body: dict[str, Any], key: str) -> None:
        url = f"{self.settings.base_url}/publish-stream/{stream}/{route}"
        response = await self.client.post(url, json=body, headers={"SlimFaas-Idempotency-Key": key})
        response.raise_for_status()
        if response.status_code != 202 or not response.json().get("MessageId"):
            raise RuntimeError("Missing Stream receipt")

    async def call(self, function: str, route: str, body: dict[str, Any]) -> httpx.Response:
        url = f"{self.settings.base_url}/function/{function}/{route}"
        response = await self.client.post(url, json=body)
        for delay in self.settings.sync_retry_delays:
            if response.status_code not in (502, 503):
                break
            await asyncio.sleep(delay)
            response = await self.client.post(url, json=body)
        response.raise_for_status()
        return response

    async def status(self) -> list[dict[str, Any]]:
        response = await self.client.get(f"{self.settings.base_url}/status-functions")
        response.raise_for_status()
        data = response.json()
        if not isinstance(data, list):
            raise ValueError("Unexpected SlimFaaS status")
        return list(data)  # pyright: ignore[reportUnknownArgumentType]

    async def store_file(self, key: UUID, content: bytes, ttl: int) -> None:
        (await self.client.post(
            f"{self.settings.base_url}/data/files",
            params={"id": str(key), "ttl": ttl},
            content=content,
        )).raise_for_status()

    async def remove_file(self, key: UUID) -> None:
        result = await self.client.delete(f"{self.settings.base_url}/data/files/{key}")
        if result.status_code != 404:
            result.raise_for_status()

    async def file(self, key: UUID) -> bytes | None:
        result = await self.client.get(f"{self.settings.base_url}/data/files/{key}")
        if result.status_code == 404:
            return None
        result.raise_for_status()
        return result.content


class Delivery(BaseModel):
    key: str
    worker: str
    route: str
    body: dict[str, Any]
    traceparent: str | None
    attempts: int
    lease_id: UUID


async def stage(
    conn: Connection, key: str, worker: str, route: str, body: dict[str, Any]
) -> None:
    await conn.execute(
        """INSERT INTO outbox (key, worker, route, body, traceparent)
           VALUES (%s, %s, %s, %s, %s) ON CONFLICT DO NOTHING""",
        (key, worker, route, Jsonb(body), current_traceparent()),
    )


class Outbox:
    def __init__(self, db: Database, gateway: Gateway, settings: DeliverySettings):
        self.db = db
        self.gateway = gateway
        self.settings = settings

    async def dispatch(self, notify: Callable[[dict[str, Any]], Awaitable[None]] | None = None) -> int:
        only_comments = notify is not None
        async with self.db.connection() as conn:
            records = await conn.execute(
                """UPDATE outbox SET attempts = attempts + 1, lease_id = %s,
                       next_at = now() + make_interval(secs => %s)
                   WHERE key IN (
                     SELECT key FROM outbox WHERE sent_at IS NULL
                       AND next_at <= now() AND attempts < %s
                       AND (worker = 'github-activity') = %s
                     ORDER BY next_at, key FOR UPDATE SKIP LOCKED LIMIT %s
                   ) RETURNING *""",
                (uuid4(), self.settings.lease_seconds, self.settings.max_attempts, only_comments,
                 self.settings.queue_batch),
            )
            pending = [Delivery.model_validate(row) for row in await records.fetchall()]
        pending.sort(key=lambda job: job.body.get("event_id", 0) if job.worker == "github-activity" else 0)
        delivered = 0
        for record in pending:
            try:
                with from_traceparent(record.traceparent):
                    if record.worker == "penguin-activity":
                        await self.gateway.publish(record.worker, record.route, record.body, record.key)
                    elif notify is not None:
                        await notify(record.body)
                    elif record.worker == "data-files":
                        await self.gateway.remove_file(UUID(record.body["id"]))
                    else:
                        await self.gateway.enqueue(record.worker, record.route, record.body)
            except (httpx.HTTPError, RuntimeError) as error:
                async with self.db.connection() as conn:
                    await conn.execute(
                        """UPDATE outbox SET last_error = %s, lease_id = NULL,
                               next_at = now() + make_interval(secs => %s)
                           WHERE key = %s AND lease_id = %s""",
                        (type(error).__name__, min(2 ** record.attempts, 60),
                         record.key, record.lease_id),
                    )
            else:
                async with self.db.connection() as conn:
                    await conn.execute(
                        """UPDATE outbox SET sent_at = now(), last_error = NULL
                           WHERE key = %s AND lease_id = %s""",
                        (record.key, record.lease_id),
                    )
                delivered += 1
        return delivered
