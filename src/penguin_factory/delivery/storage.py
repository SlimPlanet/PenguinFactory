from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from uuid import UUID, uuid4

from psycopg.types.json import Jsonb
from pydantic import BaseModel

from ..database import Connection, Database
from ..gateway import stage
from ..telemetry import trace_id
from .domain import STATE_MESSAGES, TRANSITIONS, Specification, State
from .github import GitHub, ProjectCard


class Card(BaseModel):
    item_id: str
    issue_number: int
    state: State
    spec: Specification | None = None
    a2a_task_id: str | None = None
    review_task_id: str | None = None
    reviewed_hash: str | None = None
    head_sha: str | None = None
    pull_number: int | None = None
    detail: str | None = None


class ConcurrentUpdate(RuntimeError):
    pass


class Ledger:
    def __init__(self, db: Database):
        self.db = db

    @asynccontextmanager
    async def lock(self, key: str) -> AsyncGenerator[bool]:
        async with self.db.connection() as conn:
            row = await (await conn.execute(
                "SELECT pg_try_advisory_lock(hashtextextended(%s, 0)) AS held", (key,)
            )).fetchone()
            held = bool(row and row["held"])
            await conn.commit()
            try:
                yield held
            finally:
                if held:
                    await conn.execute("SELECT pg_advisory_unlock(hashtextextended(%s, 0))", (key,))

    async def get(self, item: str) -> Card | None:
        async with self.db.connection() as conn:
            row = await (await conn.execute(
                "SELECT * FROM cards WHERE item_id = %s", (item,)
            )).fetchone()
            return Card.model_validate(row) if row else None

    async def register(self, remote: ProjectCard) -> Card:
        async with self.db.connection() as conn:
            inserted = await conn.execute(
                """INSERT INTO cards (item_id, issue_number, state) VALUES (%s, %s, %s)
                   ON CONFLICT (item_id) DO NOTHING RETURNING *""",
                (remote.id, remote.content.number, State.BACKLOG),
            )
            if row := await inserted.fetchone():
                card = Card.model_validate(row)
                await self._record_state(conn, card)
                return card
        card = await self.get(remote.id)
        assert card is not None
        return card

    async def record_delegation(self, card: Card, receipt: str) -> None:
        async with self.db.connection() as conn:
            saved = await conn.execute(
                """UPDATE cards SET a2a_task_id = %s, review_task_id = %s
                   WHERE item_id = %s AND state = %s AND a2a_task_id IS NOT DISTINCT FROM %s
                     AND review_task_id IS NULL""",
                (card.a2a_task_id or receipt, receipt if card.a2a_task_id else None,
                 card.item_id, State.SPECIFICATION, card.a2a_task_id),
            )
            if saved.rowcount != 1:
                raise ConcurrentUpdate(card.item_id)

    async def transition(
        self, card: Card, state: State, *, spec: Specification | None = None,
        reviewed_hash: str | None = None, head: str | None = None,
        pull: int | None = None, detail: str | None = None,
        finish_run: tuple[UUID, str] | None = None,
    ) -> Card:
        if state not in TRANSITIONS[card.state]:
            raise ValueError(f"{card.state} cannot transition to {state}")
        async with self.db.connection() as conn:
            cursor = await conn.execute(
                """UPDATE cards SET state = %(next)s,
                       spec = CASE WHEN %(reset)s THEN NULL ELSE coalesce(%(spec)s, spec) END,
                       reviewed_hash = CASE WHEN %(reset)s THEN NULL
                                            ELSE coalesce(%(hash)s, reviewed_hash) END,
                       head_sha = coalesce(%(head)s, head_sha), pull_number = coalesce(%(pull)s, pull_number),
                       a2a_task_id = CASE WHEN %(reset)s THEN NULL ELSE a2a_task_id END,
                       review_task_id = CASE WHEN %(reset)s THEN NULL ELSE review_task_id END,
                       detail = %(detail)s, changed_at = now()
                   WHERE item_id = %(item)s AND state = %(previous)s RETURNING *""",
                {
                    "next": state, "previous": card.state, "item": card.item_id,
                    "reset": state == State.BACKLOG,
                    "spec": Jsonb(spec.model_dump()) if spec else None, "hash": reviewed_hash,
                    "head": head, "pull": pull, "detail": detail,
                },
            )
            row = await cursor.fetchone()
            if row is None:
                raise ConcurrentUpdate(card.item_id)
            updated = Card.model_validate(row)
            if finish_run:
                run_id, status = finish_run
                closed = await conn.execute(
                    """UPDATE development_runs SET status = %s, finished_at = now(), diagnostic = %s
                       WHERE id = %s AND item_id = %s AND finished_at IS NULL""",
                    (status, detail, run_id, card.item_id),
                )
                if closed.rowcount != 1:
                    raise ConcurrentUpdate(card.item_id)
            await self._record_state(conn, updated, previous=card.state, message=detail)
            if state == State.QUEUED:
                await conn.execute(
                    """INSERT INTO development_runs (id, item_id, reviewed_hash, status)
                       VALUES (%s, %s, %s, 'queued')""",
                    (uuid4(), updated.item_id, updated.reviewed_hash),
                )
            return updated

    async def retry_development(self, card: Card) -> Card:
        retryable = card.state == State.FAILED
        if not retryable or card.spec is None or card.reviewed_hash != card.spec.fingerprint():
            raise ValueError("Only failed or interrupted development with an intact approval can be retried")
        async with self.db.connection() as conn:
            cursor = await conn.execute(
                """UPDATE cards SET state = %s, detail = %s, changed_at = now()
                   WHERE item_id = %s AND state = %s AND reviewed_hash = %s
                     AND NOT publish_attempted AND head_sha IS NULL AND pull_number IS NULL
                     AND NOT EXISTS (SELECT 1 FROM development_runs
                                     WHERE item_id = cards.item_id AND finished_at IS NULL)
                   RETURNING *""",
                (State.READY, "Retry approved development before any publication", card.item_id,
                 card.state, card.reviewed_hash),
            )
            row = await cursor.fetchone()
            if row is None:
                raise ConcurrentUpdate(card.item_id)
            updated = Card.model_validate(row)
            await self._record_state(
                conn, updated, previous=card.state,
                message="Le développeur reprend la même issue avec la spécification déjà approuvée.",
            )
            return updated

    async def history(self, item: str) -> list[dict[str, object]]:
        async with self.db.connection() as conn:
            rows = await conn.execute(
                """SELECT id, job_id, status, created_at, started_at, finished_at, diagnostic
                   FROM development_runs WHERE item_id = %s ORDER BY created_at DESC""", (item,),
            )
            return list(await rows.fetchall())

    async def report(self, card: Card, message: str) -> None:
        async with self.db.connection() as conn:
            await self._record_state(conn, card, previous=card.state, message=message)

    async def _record_state(
        self, conn: Connection, card: Card, *, previous: State | None = None, message: str | None = None,
    ) -> None:
        current_trace = trace_id()
        message = message or STATE_MESSAGES[card.state]
        event = await (await conn.execute(
            """INSERT INTO card_events (item_id, state, trace_id, previous_state, message)
               VALUES (%s, %s, %s, %s, %s) RETURNING id""",
            (card.item_id, card.state, current_trace, previous, message),
        )).fetchone()
        assert event is not None
        payload = {"item_id": card.item_id, "state": card.state, "previous_state": previous,
                   "issue_number": card.issue_number, "trace_id": current_trace, "message": message}
        await stage(conn, f"event:{card.item_id}:{event['id']}", "penguin-activity", "card", payload)
        await stage(conn, f"comment:{card.item_id}:{event['id']}", "github-activity", "comment",
                    {**payload, "event_id": event["id"], "notification_id": str(uuid4())})

    async def create_need(self, github: GitHub, key: UUID, title: str, body: str) -> int:
        async with self.lock(f"issue:{key}") as locked:
            if not locked:
                raise ConcurrentUpdate(str(key))
            async with self.db.connection() as conn:
                await conn.execute("INSERT INTO issue_requests (id) VALUES (%s) ON CONFLICT DO NOTHING",
                                   (key,))
                row = await (await conn.execute(
                    "SELECT issue_number, attempted FROM issue_requests WHERE id = %s", (key,)
                )).fetchone()
            assert row is not None
            if row["issue_number"]:
                issue = await github.issue(row["issue_number"])
            else:
                issue = await github.issue_by_marker(key)
                if issue is None and row["attempted"]:
                    raise ConcurrentUpdate("Previous issue creation is awaiting reconciliation")
                if issue is None:
                    async with self.db.connection() as conn:
                        await conn.execute("UPDATE issue_requests SET attempted = true WHERE id = %s",
                                           (key,))
                    issue = await github.create_issue(title, body, key)
                async with self.db.connection() as conn:
                    await conn.execute("UPDATE issue_requests SET issue_number = %s WHERE id = %s",
                                       (issue["number"], key))
            field, cards = await github.board()
            matching = next((card for card in cards if card.content.number == issue["number"]), None)
            if matching is None:
                item = await github.attach(issue["node_id"])
                await github.move(field, item, State.BACKLOG)
            elif matching.status is None:
                await github.move(field, matching.id, State.BACKLOG)
            return int(issue["number"])
