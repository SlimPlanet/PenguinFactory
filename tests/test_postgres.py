from pathlib import Path
from uuid import uuid4

import httpx
import pytest

from penguin_factory.database import Database
from penguin_factory.delivery.domain import State
from penguin_factory.delivery.github import ProjectCard
from penguin_factory.delivery.storage import Ledger
from penguin_factory.gateway import Gateway
from penguin_factory.knowledge.storage import Knowledge
from penguin_factory.settings import load_settings

pytestmark = pytest.mark.integration


async def test_real_postgresql_document_deduplication_and_versioning() -> None:
    settings = load_settings()
    db = Database(settings.database)
    await db.pool.open(wait=True)
    name = f"postgres-qualification-{uuid4()}.md"
    try:
        await db.migrate(Path("migrations"))
        async with httpx.AsyncClient() as client:
            knowledge = Knowledge(db, Gateway(settings.gateway, client), settings.knowledge)
            first = await knowledge.accept(name, b"Version 1")
            duplicate = await knowledge.accept(name, b"Version 1")
            assert duplicate.id == first.id and duplicate.version == 1
            second = await knowledge.accept(name, b"Version 2")
            assert second.id != first.id and second.version == 2
            assert await knowledge.delete(first.id)
            assert await knowledge.delete(second.id)
            reopened = await knowledge.accept(name, b"Version 1")
            assert reopened.id == first.id and reopened.version == 3
            assert await knowledge.delete(reopened.id)
    finally:
        await db.pool.close()


async def test_real_postgresql_advisory_lock_excludes_a_second_worker() -> None:
    db = Database(load_settings().database)
    await db.pool.open(wait=True)
    try:
        ledger = Ledger(db)
        key = f"qualification:{uuid4()}"
        async with ledger.lock(key) as claimed:
            assert claimed
            async with ledger.lock(key) as duplicate:
                assert not duplicate
        async with ledger.lock(key) as resumed:
            assert resumed
    finally:
        await db.pool.close()


async def test_real_postgresql_keeps_transition_and_report_for_delivery() -> None:
    db = Database(load_settings().database)
    await db.pool.open(wait=True)
    key = uuid4()
    item = str(key)
    try:
        await db.migrate(Path("migrations"))
        ledger = Ledger(db)
        card = await ledger.register(ProjectCard.model_validate({
            "id": item, "status": "Backlog", "content": {
                "id": item, "number": key.int % 1_000_000_000 + 100_000, "title": "Activity test",
                "body": "Exercise the audit log", "url": "https://example.com/issue",
                "repository": {"nameWithOwner": "SlimPlanet/PenguinCalculator"},
            },
        }))
        card = await ledger.transition(card, State.SPECIFICATION, detail="Le PO prépare les critères.")
        await ledger.report(card, "Le PO a lu deux sources.")
        async with db.connection() as conn:
            records = await conn.execute(
                "SELECT previous_state, state, message FROM card_events WHERE item_id = %s ORDER BY id",
                (item,),
            )
            history = await records.fetchall()
            assert [(row["previous_state"], row["state"]) for row in history] == [
                (None, "Backlog"), ("Backlog", "Specification"), ("Specification", "Specification"),
            ]
            assert history[-1]["message"] == "Le PO a lu deux sources."
            records = await conn.execute(
                "SELECT body FROM outbox WHERE worker = 'github-activity' AND body->>'item_id' = %s", (item,),
            )
            assert len({row["body"]["notification_id"] for row in await records.fetchall()}) == 3
    finally:
        async with db.connection() as conn:
            await conn.execute("DELETE FROM outbox WHERE body->>'item_id' = %s", (item,))
            await conn.execute("DELETE FROM card_events WHERE item_id = %s", (item,))
            await conn.execute("DELETE FROM cards WHERE item_id = %s", (item,))
        await db.pool.close()
