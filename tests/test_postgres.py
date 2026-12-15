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


async def test_job_stop_retry_and_replayed_receipt_are_fenced() -> None:
    from uuid import UUID

    from penguin_factory.delivery.domain import CalculatorExample, Specification
    from penguin_factory.delivery.github import GitHub, Issue, ProjectField, Pull
    from penguin_factory.delivery.runs import Development

    settings = load_settings()
    db = Database(settings.database)
    ledger = Ledger(db)
    item = str(uuid4())
    specification = Specification(
        functional_need="Add strings", architecture=["Decimal"], non_functional=["Exact"],
        acceptance=["1 + 2 = 3"], unit_tests=["1 + 2"], integration_tests=["POST"],
        e2e_scenarios=["3"], success_conditions=["CI"], questions=[], references=["rules"],
        calculator_examples=[CalculatorExample(operation="add", left="1", right="2", result="3", error=None)],
    )
    remote = ProjectCard.model_validate({
        "id": item, "status": "Queued", "content": {
            "id": item, "number": uuid4().int % 1_000_000_000, "title": "Jobs",
            "body": "Approval", "url": "https://example.com/",
            "repository": {"nameWithOwner": settings.github.repository},
        },
    })
    submitted: list[UUID] = []
    deleted: list[str] = []

    class Board(GitHub):
        async def board(self) -> tuple[ProjectField, list[ProjectCard]]:
            return ProjectField(id="field", options=[]), [remote]

        async def move(self, field: ProjectField, item_id: str, state: State) -> None:
            remote.status = state

        async def specification_matches(self, issue: Issue, specification: Specification) -> bool:
            return True

        async def branch_exists(self, branch: str) -> bool:
            return False

        async def pull_for_branch(self, branch: str) -> Pull | None:
            return None

    def transport(request: httpx.Request) -> httpx.Response:
        import json
        if request.method == "POST":
            submitted.append(UUID(json.loads(request.content)["Args"][0]))
            return httpx.Response(202, json={"Id": str(len(submitted))})
        if request.method == "DELETE":
            deleted.append(request.url.path)
            return httpx.Response(200)
        return httpx.Response(200, json=[
            {"Id": str(i + 1), "Status": "Running"} for i in range(len(submitted))
        ])

    async with db.pool, httpx.AsyncClient(transport=httpx.MockTransport(transport)) as client:
        await db.migrate(Path("migrations"))
        controller = Development(ledger, Board(client, settings.github), Gateway(settings.gateway, client))
        try:
            card = await ledger.register(remote)
            card = await ledger.transition(card, State.SPECIFICATION)
            card = await ledger.transition(card, State.TO_REVIEW, spec=specification)
            card = await ledger.transition(card, State.READY, reviewed_hash=specification.fingerprint())
            await ledger.transition(card, State.QUEUED)
            await controller.reconcile()
            await controller.reconcile()
            assert len(submitted) == 1
            first = submitted[0]
            await controller.control(item, "stop", first)
            assert deleted == ["/job/penguin-developer/1"]
            assert await controller.active(item) is None
            await controller.control(item, "retry", first)
            approved = await ledger.get(item)
            assert approved and approved.state == State.READY
            remote.status = State.FAILED  # Simulate a lost GitHub move following the local commit.
            await controller.reconcile()
            assert remote.status == State.READY
            await ledger.transition(approved, State.QUEUED)
            await controller.reconcile()
            assert len(set(submitted)) == 2
            assert deleted == ["/job/penguin-developer/1"] * 3
            with pytest.raises(ValueError):
                await controller.control(item, "stop", first)
            async with db.connection() as conn:
                late = await conn.execute(
                    "UPDATE development_runs SET status='verified' WHERE id = %s AND status='running'",
                    (first,),
                )
                assert late.rowcount == 0
            assert [entry["status"] for entry in await ledger.history(item)] == ["submitted", "stopped"]
        finally:
            async with db.connection() as conn:
                await conn.execute("DELETE FROM outbox WHERE body->>'item_id' = %s", (item,))
                await conn.execute("DELETE FROM card_events WHERE item_id = %s", (item,))
                await conn.execute("DELETE FROM cards WHERE item_id = %s", (item,))
