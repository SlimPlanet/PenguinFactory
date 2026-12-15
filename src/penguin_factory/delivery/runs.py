"""Coordinate one cancellable SlimFaas Job per approved development attempt."""

import logging
from datetime import datetime
from uuid import UUID

import httpx
from pydantic import BaseModel

from ..gateway import Gateway
from .developer import VerifiedSources
from .domain import State
from .github import GitHub, ProjectCard, ProjectField
from .storage import Card, ConcurrentUpdate, Ledger

logger = logging.getLogger(__name__)


class Attempt(BaseModel):
    id: UUID
    item_id: str
    status: str
    job_id: str | None
    reviewed_hash: str
    sources: VerifiedSources | None
    diagnostic: str | None
    created_at: datetime
    started_at: datetime | None


class Development:
    def __init__(self, ledger: Ledger, github: GitHub, gateway: Gateway):
        self.ledger = ledger
        self.github = github
        self.gateway = gateway

    async def active(self, item: str) -> Attempt | None:
        async with self.ledger.db.connection() as conn:
            row = await (
                await conn.execute(
                    "SELECT * FROM development_runs WHERE item_id = %s AND finished_at IS NULL",
                    (item,),
                )
            ).fetchone()
        return Attempt.model_validate(row) if row else None

    async def control(self, item: str, action: str, expected: UUID | None) -> None:
        async with self.ledger.lock(item) as held:
            if not held:
                raise ConcurrentUpdate("Card is being updated. Refresh and retry.")
            field, board = await self.github.board()
            remote = next((entry for entry in board if entry.id == item), None)
            card = await self.ledger.get(item)
            if not card or not remote or not card.spec:
                raise ValueError("Unknown card or missing specification")
            run = await self.active(item)
            if action == "stop":
                if not run or run.id != expected or run.status == "publishing":
                    raise ValueError("This attempt is no longer stoppable")
                # Commit cancellation first. Even a late process cannot hand its result to the publisher.
                await self.ledger.transition(
                    card,
                    State.FAILED,
                    detail="Arrêt demandé par l’utilisateur.",
                    finish_run=(run.id, "stopped"),
                )
                if run.job_id:
                    try:
                        await self.gateway.stop_code(run.job_id)
                    except httpx.HTTPError:
                        logger.warning("Job %s fenced, deletion pending", run.job_id)
                await self.github.move(field, item, State.FAILED)
                return
            history = await self.ledger.history(item)
            if (
                action != "retry"
                or run
                or card.state != State.FAILED
                or (history and expected != history[0]["id"])
            ):
                raise ValueError("Refresh the card before retrying")
            if not await self.github.specification_matches(remote.content, card.spec):
                raise ValueError("The reviewed specification changed")
            branch = self.github.feature_branch(card.issue_number)
            if await self.github.branch_exists(branch) or await self.github.pull_for_branch(branch):
                raise ValueError("Reconcile the existing branch or PR before retrying")
            await self.ledger.retry_development(card)
            await self.github.move(field, item, State.READY)

    async def reconcile(self) -> None:
        async with self.ledger.db.connection() as conn:
            rows = await (
                await conn.execute(
                    """SELECT item_id, array_agg(job_id) FILTER (WHERE status IN ('failed', 'stopped'))
                              AS cancelled
                       FROM development_runs WHERE finished_at IS NULL
                       OR (status IN ('failed', 'stopped') AND finished_at > now() - interval '1 hour')
                       GROUP BY item_id"""
                )
            ).fetchall()
        if not rows:
            return
        jobs = await self.gateway.code_status()
        field, board = await self.github.board()
        for row in rows:
            item = row["item_id"]
            # A retry may already be active while a previous cancellation awaits delivery.
            cancelled: list[str] = row["cancelled"] or []
            for job in cancelled:
                if job in jobs and jobs[job] not in {"Failed", "Succeeded"}:
                    try:
                        await self.gateway.stop_code(job)
                    except httpx.HTTPError:
                        logger.warning("Job %s fenced, deletion pending", job)
            remote = next((entry for entry in board if entry.id == item), None)
            async with self.ledger.lock(item) as held:
                if not held:
                    continue
                try:
                    run = await self.active(item)
                    card = await self.ledger.get(item)
                    if run and card and remote:
                        await self._process(run, card, remote, field, jobs)
                    elif not run and card and remote and card.state in {State.FAILED, State.READY}:
                        # The database commits before the GitHub move, which can fail independently.
                        if remote.status != card.state and remote.status in {
                            State.FAILED, State.READY, State.QUEUED, State.CODING,
                        }:
                            await self.github.move(field, item, card.state)
                except (RuntimeError, ValueError, httpx.HTTPError) as error:
                    # Re-read the remote branch and PR on the next tick after an ambiguous write.
                    logger.warning("Development reconciliation %s: %s", item, type(error).__name__)
                    async with self.ledger.db.connection() as conn:
                        await conn.execute(
                            """UPDATE development_runs SET diagnostic = %s
                               WHERE item_id = %s AND finished_at IS NULL AND diagnostic IS NULL""",
                            (f"Reconciliation pending ({type(error).__name__})", item),
                        )

    async def _process(
        self,
        run: Attempt,
        card: Card,
        remote: ProjectCard,
        field: ProjectField,
        jobs: dict[str, str],
    ) -> None:
        if (
            not card.spec
            or card.reviewed_hash != run.reviewed_hash
            or (card.spec.fingerprint() != run.reviewed_hash or not card.spec.calculator_examples)
        ):
            await self._fail(run, card, field, "Missing approved acceptance examples or changed approval.")
            return
        if run.status == "queued":
            async with self.ledger.db.connection() as conn:
                await conn.execute(
                    "UPDATE development_runs SET status = 'submitted' WHERE id = %s",
                    (run.id,),
                )
            git = self.github.settings
            job_id = await self.gateway.submit_code(run.id, git.repository, git.default_branch)
            async with self.ledger.db.connection() as conn:
                await conn.execute("UPDATE development_runs SET job_id = %s WHERE id = %s", (job_id, run.id))
            return
        if run.status in {"submitted", "running"}:
            status = jobs.get(run.job_id or "")
            age = (datetime.now().astimezone() - (run.started_at or run.created_at)).total_seconds()
            if status in {"Failed", "ImagePullBackOff", "Succeeded"} or (
                not status and age > 180 or run.started_at and age > 1800
            ):
                await self._fail(run, card, field, run.diagnostic or f"Job {status or 'missing or expired'}")
                if run.job_id and status == "Running":
                    await self.gateway.stop_code(run.job_id)
                return
            if run.status == "running" and card.state == State.QUEUED:
                card = await self.ledger.transition(card, State.CODING)
            if card.state == State.CODING and remote.status == State.QUEUED:
                await self.github.move(field, card.item_id, State.CODING)
            return
        if run.status == "verified" and jobs.get(run.job_id or "") != "Succeeded":
            if jobs.get(run.job_id or "") in {"Failed", "ImagePullBackOff"}:
                await self._fail(run, card, field, "Job failed after verification")
            elif not jobs.get(run.job_id or ""):
                # The Jobs list can lag the database by one reconciliation cycle.
                pending = "Awaiting SlimFaas completion receipt"
                if run.diagnostic != pending:
                    async with self.ledger.db.connection() as conn:
                        await conn.execute(
                            "UPDATE development_runs SET diagnostic = %s WHERE id = %s",
                            (pending, run.id),
                        )
                    return
                await self._fail(
                    run, card, field, "Job receipt unavailable. Verify again before publication."
                )
            return
        if run.sources is None:
            raise RuntimeError("Missing verified sources")
        if not await self.github.specification_matches(remote.content, card.spec):
            if run.status != "publishing":
                await self._fail(run, card, field, "GitHub specification changed before publication.")
            return
        if card.state == State.QUEUED:
            card = await self.ledger.transition(card, State.CODING)
        branch = self.github.feature_branch(card.issue_number)
        if run.status == "verified":
            if (
                remote.status not in {State.CODING, State.QUEUED, State.READY}
                or await self.github.branch_exists(branch)
                or await self.github.pull_for_branch(branch)
                or await self.github.branch_head(self.github.settings.default_branch) != run.sources.base
            ):
                await self._fail(
                    run, card, field, "Review the base, branch, PR and card status before retrying."
                )
                return
            async with self.ledger.db.connection() as conn:
                await conn.execute(
                    "UPDATE development_runs SET status = 'publishing', diagnostic = NULL WHERE id = %s",
                    (run.id,),
                )
                await conn.execute(
                    """UPDATE cards SET publish_attempted = true, verified_sources =
                       (SELECT sources FROM development_runs WHERE id = %s) WHERE item_id = %s""",
                    (run.id, card.item_id),
                )
        head = await self.github.publish_sources(
            branch,
            run.sources.base,
            run.sources.files,
            f"Implement calculator issue #{card.issue_number}",
        )
        pull = await self.github.pull_for_branch(branch)
        if pull is None:
            pull = await self.github.open_pull(remote.content.title, branch, card.issue_number)
        if pull.head["sha"] != head:
            raise RuntimeError("The pull request differs from the verified commit")
        await self.ledger.transition(
            card,
            State.TESTING,
            pull=pull.number,
            head=head,
            detail=f"PR #{pull.number} ({head[:8]}). Le QA attend la CI.",
            finish_run=(run.id, "published"),
        )
        await self.github.move(field, card.item_id, State.TESTING)

    async def _fail(self, run: Attempt, card: Card, field: ProjectField, message: str) -> None:
        await self.ledger.transition(card, State.FAILED, detail=message, finish_run=(run.id, "failed"))
        await self.github.move(field, card.item_id, State.FAILED)
