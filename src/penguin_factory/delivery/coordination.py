from typing import Protocol

from ..agents.a2a import A2ASpecifier
from ..agents.models import Library
from ..settings import DeliverySettings
from .domain import State, verdict
from .github import GitHub, ProjectCard, ProjectField
from .storage import Card, Ledger


class Builder(Protocol):
    async def build(self, card: Card, issue: ProjectCard, field: ProjectField) -> None: ...


class Coordination:
    def __init__(
        self, github: GitHub, ledger: Ledger, specifier: A2ASpecifier,
        library: Library, settings: DeliverySettings,
    ):
        self.github = github
        self.ledger = ledger
        self.specifier = specifier
        self.library = library
        self.settings = settings

    async def specify(self) -> int:
        field, board = await self.github.board()
        handled = 0
        for remote in board:
            if handled >= self.settings.item_budget:
                break
            if remote.status not in {State.BACKLOG, State.SPECIFICATION, State.TO_REVIEW, State.BLOCKED}:
                continue
            async with self.ledger.lock(remote.id) as held:
                if held and await self._specify_card(field, remote):
                    handled += 1
        return handled

    async def _specify_card(self, field: ProjectField, remote: ProjectCard) -> bool:
        card = await self.ledger.register(remote)
        if card.state == State.BLOCKED and remote.status == State.BACKLOG:
            card = await self.ledger.transition(card, State.BACKLOG)
            async with self.ledger.db.connection() as conn:
                await conn.execute("UPDATE cards SET a2a_task_id = NULL WHERE item_id = %s", (remote.id,))
        if card.state == State.BACKLOG and remote.status == State.BACKLOG:
            card = await self.ledger.transition(card, State.SPECIFICATION)
        if card.state in {State.TO_REVIEW, State.BLOCKED, State.FAILED}:
            if remote.status in {State.BACKLOG, State.SPECIFICATION}:
                if card.spec:
                    await self._write_spec(card, remote)
                await self.github.move(field, remote.id, card.state)
            return False
        if card.state != State.SPECIFICATION:
            return False
        if remote.status == State.BACKLOG:
            await self.github.move(field, remote.id, State.SPECIFICATION)
        original = remote.content.body.split("<!-- penguin-spec:", 1)[0].strip()
        async with self.ledger.db.connection() as conn:
            row = await (await conn.execute(
                "SELECT a2a_task_id FROM cards WHERE item_id = %s", (remote.id,)
            )).fetchone()
        assert row
        task_id: str | None = row["a2a_task_id"]
        if task_id is None:
            evidence = await self.library.search(f"{remote.content.title} {original}"[:1000])
            context = "\n".join(
                f"{item.name} v{item.version} fragment {item.position}: {item.content}"
                for item in evidence
            )
            task_id = await self.specifier.submit(
                f"Feature: {remote.content.title}\nBrief: {original}\nProject rules:\n{context}"
            )
            async with self.ledger.db.connection() as conn:
                await conn.execute("UPDATE cards SET a2a_task_id = %s WHERE item_id = %s",
                                   (task_id, remote.id))
            return True
        try:
            proposal = await self.specifier.result(task_id)
        except (RuntimeError, ValueError):
            failed = await self.ledger.transition(card, State.FAILED, detail="A2A specification failed")
            await self.github.move(field, failed.item_id, failed.state)
            return True
        if proposal is None:
            return False
        state = State.TO_REVIEW if proposal.ready() else State.BLOCKED
        updated = await self.ledger.transition(card, state, spec=proposal)
        await self._write_spec(updated, remote)
        await self.github.move(field, remote.id, state)
        return True

    async def _write_spec(self, card: Card, remote: ProjectCard) -> None:
        assert card.spec is not None
        original = remote.content.body.split("<!-- penguin-spec:", 1)[0].strip()
        await self.github.update_issue(card.issue_number, card.spec.issue_body(original))

    async def dispatch(self) -> int:
        field, board = await self.github.board()
        handled = 0
        for remote in board:
            if handled >= self.settings.item_budget:
                break
            if remote.status not in {State.READY, State.QUEUED}:
                continue
            async with self.ledger.lock(remote.id) as held:
                if not held:
                    continue
                card = await self.ledger.get(remote.id)
                if card is None or card.spec is None:
                    continue
                fingerprint = card.spec.fingerprint()
                original = remote.content.body.split("<!-- penguin-spec:", 1)[0].strip()
                exact_review = remote.content.body.strip() == card.spec.issue_body(original).strip()
                if card.state == State.TO_REVIEW and remote.status == State.READY and exact_review:
                    card = await self.ledger.transition(card, State.READY, reviewed_hash=fingerprint)
                if card.state == State.READY and exact_review and card.spec and card.spec.ready():
                    card = await self.ledger.transition(card, State.QUEUED)
                    handled += 1
                if card.state == State.QUEUED and remote.status == State.READY:
                    await self.github.move(field, remote.id, State.QUEUED)
        return handled

    async def qa(self) -> int:
        field, board = await self.github.board()
        handled = 0
        for remote in board:
            if handled >= self.settings.item_budget:
                break
            async with self.ledger.lock(remote.id) as held:
                if not held:
                    continue
                card = await self.ledger.get(remote.id)
                if not card or not card.pull_number or not card.head_sha:
                    continue
                pull = await self.github.pull(card.pull_number)
                if card.state in {State.TESTING, State.REVIEW} and pull.head["sha"] != card.head_sha:
                    card = await self.ledger.transition(
                        card, State.FAILED, detail="PR head changed after testing",
                    )
                if card.state == State.TESTING:
                    result = verdict(await self.github.checks(str(card.head_sha)), self.settings.checks)
                    if result == "waiting":
                        continue
                    target = State.REVIEW if result == "passed" else State.FAILED
                    card = await self.ledger.transition(card, target, detail=f"GitHub Actions {result}")
                if card.state == State.REVIEW and pull.merged_at:
                    card = await self.ledger.transition(card, State.DONE)
                if card.state in {State.REVIEW, State.DONE, State.FAILED} and remote.status != card.state:
                    await self.github.move(field, remote.id, card.state)
                    handled += 1
        return handled
