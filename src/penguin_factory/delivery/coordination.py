import httpx

from ..agents.a2a import Peer
from ..agents.collaboration import Review
from ..agents.models import Library
from ..settings import DeliverySettings
from .domain import Specification, State, verdict
from .github import GitHub, ProjectCard, ProjectField
from .storage import Card, Ledger


def reconcile_specification(draft: Specification, revision: Specification) -> Specification:
    """The PO revises open questions. Earlier examples still bind the proposal."""
    questions = list(dict.fromkeys(revision.questions))
    examples = {(case.operation, case.left, case.right): case for case in draft.calculator_examples}
    for case in revision.calculator_examples:
        key = case.operation, case.left, case.right
        if key in examples and examples[key] != case:
            questions.append(f"Confirmer le résultat de {case.operation}({case.left}, {case.right}).")
        else:
            examples[key] = case
    if len(examples) > 12:
        questions.append("Sélectionner au plus douze cas d’acceptation.")
    if not examples:
        questions.append("Quels exemples HTTP permettront de vérifier cette opération ?")
    return revision.model_copy(update={
        "calculator_examples": list(examples.values())[:12],
        "questions": questions,
        "acceptance": list(dict.fromkeys([*draft.acceptance, *revision.acceptance])),
        "references": list(dict.fromkeys([*draft.references, *revision.references])),
    })


class Coordination:
    def __init__(
        self, github: GitHub, ledger: Ledger, specifier: Peer[Specification], reviewer: Peer[Review],
        library: Library, settings: DeliverySettings,
    ):
        self.github = github
        self.ledger = ledger
        self.specifier = specifier
        self.reviewer = reviewer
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

        async def remember(receipt: str) -> None:
            await self.ledger.record_delegation(card, receipt)

        task_id = card.a2a_task_id
        try:
            if task_id is None:
                evidence = await self.library.search(f"{remote.content.title} {remote.content.brief}"[:1000])
                context = "\n".join(
                    f"{item.name} v{item.version} fragment {item.position}: {item.content}"
                    for item in evidence
                )
                await self.specifier.submit(
                    f"Feature: {remote.content.title}\nBrief: {remote.content.brief}\n"
                    f"Project rules:\n{context}", sender="manager", on_receipt=remember,
                )
                await self.ledger.report(card, f"A2A · Manager → PO · Brouillon, {len(evidence)} sources.")
                return True
            initial = await self.specifier.result(task_id)
            if initial is None:
                return False
            conversation, draft = initial
            review_id = card.review_task_id
            if not review_id:
                review_id = await self.reviewer.submit(
                    task_id, sender="manager", context=conversation, on_receipt=remember,
                )
                await self.ledger.report(
                    card, f"A2A · Manager → Développeur · Relecture de la proposition ({review_id}).",
                )
            review = await self.reviewer.result(review_id)
            if review is None:
                return False
            context_id, exchange = review
            if context_id != conversation or str(exchange.draft_id) != task_id:
                raise ValueError("Mismatched A2A review")
            answer = await self.specifier.result(str(exchange.revision_id))
            if answer is None:
                return False
            if answer[0] != conversation or str(exchange.revision_id) == task_id:
                raise ValueError("Mismatched A2A revision")
            proposal = reconcile_specification(draft, answer[1])
            await self.ledger.report(card, f"A2A · Développeur → PO · {exchange.question}")
        except httpx.HTTPError:
            # A temporary transport failure must not discard a previously received task ID.
            return False
        except (RuntimeError, ValueError):
            failed = await self.ledger.transition(
                card, State.BLOCKED, detail="Échange A2A incomplet. Replacer la carte dans Backlog.",
            )
            await self.github.move(field, failed.item_id, failed.state)
            return True
        state = State.TO_REVIEW if proposal.ready() else State.BLOCKED
        summary = (
            f"A2A · PO → Manager · Spécification révisée avec {len(proposal.calculator_examples)} "
            f"cas d’acceptation et {len(proposal.references)} référence(s)."
        )
        if state == State.TO_REVIEW:
            summary += " La spécification attend une validation humaine."
        elif proposal.questions:
            summary += f" {len(proposal.questions)} question(s) attendent une réponse."
        else:
            summary += " Des critères de préparation restent à compléter."
        resolved = [question for question in draft.questions if question not in proposal.questions]
        if resolved:
            summary += " Vérifiez les réponses du PO aux questions initiales. " + " ".join(resolved)
        updated = await self.ledger.transition(card, state, spec=proposal, detail=summary)
        await self._write_spec(updated, remote)
        await self.github.move(field, remote.id, state)
        return True

    async def _write_spec(self, card: Card, remote: ProjectCard) -> None:
        assert card.spec is not None
        await self.github.publish_specification(remote.content, card.spec)

    async def dispatch(self) -> int:
        if not self.settings.developer_enabled:
            return 0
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
                exact_review = await self.github.specification_matches(remote.content, card.spec)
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
                head_sha = card.head_sha
                pull = await self.github.pull(card.pull_number)
                current = str(pull.head["sha"])
                if card.state in {State.TESTING, State.REVIEW} and current != head_sha:
                    if await self.github.same_commit_content(head_sha, current):
                        head_sha = current
                        card = await self.ledger.transition(
                            card, State.TESTING, head=head_sha,
                            detail="Le code est identique. Le QA vérifie la CI du nouveau commit.",
                        )
                        if remote.status != State.TESTING:
                            await self.github.move(field, remote.id, State.TESTING)
                            remote = remote.model_copy(update={"status": State.TESTING})
                    else:
                        card = await self.ledger.transition(
                            card, State.FAILED, detail="Le code ou le parent du commit vérifié a changé.",
                        )
                if card.state == State.TESTING:
                    reports = await self.github.checks(head_sha)
                    result = verdict(reports, self.settings.checks)
                    if result == "waiting":
                        continue
                    target = State.REVIEW if result == "passed" else State.FAILED
                    checks = ", ".join(self.settings.checks)
                    outcome = "a confirmé les contrôles" if result == "passed" else "a détecté un échec"
                    detail = f"Le QA {outcome} sur le commit {head_sha[:8]} ({checks})."
                    if result == "passed":
                        detail += f" La PR #{card.pull_number} attend une revue humaine."
                        if any(check.name == "DCO" and check.conclusion == "action_required"
                               for check in reports):
                            detail += " Le contrôle DCO attend le sign-off de l’auteur."
                    card = await self.ledger.transition(card, target, detail=detail)
                if card.state == State.REVIEW and pull.merged_at:
                    card = await self.ledger.transition(card, State.DONE)
                if card.state in {State.REVIEW, State.DONE, State.FAILED} and remote.status != card.state:
                    await self.github.move(field, remote.id, card.state)
                    handled += 1
        return handled
