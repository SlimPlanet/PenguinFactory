import json
from pathlib import Path
from unittest.mock import AsyncMock
from uuid import uuid4

import httpx
import pytest
from fasta2a.pydantic_ai import agent_to_a2a  # pyright: ignore[reportMissingTypeStubs]
from pydantic_ai import Agent
from pydantic_ai.models.test import TestModel as ScriptedModel

from penguin_factory.agents.a2a import Peer, TaskStorage
from penguin_factory.agents.collaboration import Question, Repair, Review, review_app, skill
from penguin_factory.agents.models import Library
from penguin_factory.database import Database
from penguin_factory.delivery.coordination import Coordination, reconcile_specification
from penguin_factory.delivery.developer import CodeGenerationError, Developer, Verification, http_observation
from penguin_factory.delivery.domain import CalculatorExample, Specification, State
from penguin_factory.delivery.github import GitHub, Issue, ProjectCard, ProjectField
from penguin_factory.delivery.storage import Card, Ledger
from penguin_factory.settings import load_settings


def test_qa_receives_only_structured_http_observations() -> None:
    report = "VERIFIER_HTTP case 2: expected 200 {'result': '3.50'}; received 200 "
    fields = {"case_number": 2, "expected_status": 200, "actual_status": 200}
    assert http_observation(report + "{'result': '3.5'}") == {**fields, "actual_result": "3.5"}
    assert http_observation(report + "{'result': 'arbitrary text'}") == fields
    assert http_observation("Traceback: unrelated") == {}


def addition() -> Specification:
    return Specification(
        functional_need="Add strings", architecture=["Decimal"], non_functional=["Exact"],
        acceptance=["1.20 + 2.3 = 3.50"], unit_tests=["1 + 2"], integration_tests=["POST"],
        e2e_scenarios=["3"], success_conditions=["CI"], questions=[], references=["rules"],
        calculator_examples=[
            CalculatorExample(operation="add", left="1.20", right="2.3", result="3.50", error=None),
        ],
    )


def test_po_can_answer_a_draft_question_but_new_questions_still_block() -> None:
    draft = addition()
    draft.questions.append("How many decimal places?")
    revision = addition()
    revision.acceptance.append("Use the larger input scale including trailing zeros.")
    assert reconcile_specification(draft, revision).ready()
    assert draft.questions == ["How many decimal places?"]
    revision.questions.append("What rounding applies?")
    assert not reconcile_specification(draft, revision).ready()


def test_reviewer_cannot_remove_examples_or_silently_change_expected_results() -> None:
    draft = addition()
    revision = addition()
    revision.questions.append("What about rounding?")
    revision.calculator_examples[0].result = "3.5"
    revision.acceptance = ["Format decimals."]
    merged = reconcile_specification(draft, revision)
    assert not merged.ready() and len(merged.questions) == 2
    assert merged.calculator_examples == draft.calculator_examples
    assert merged.acceptance == [*draft.acceptance, "Format decimals."]
    draft.calculator_examples.clear()
    revision.calculator_examples.clear()
    assert not reconcile_specification(revision, revision).ready()


async def test_task_read_recovers_from_a_retiring_replica() -> None:
    requests: list[str] = []

    def respond(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        requests.append(body["method"])
        if len(requests) == 1:
            return httpx.Response(503)
        return httpx.Response(200, json={
            "jsonrpc": "2.0", "id": body["id"],
            "result": {"id": "draft", "contextId": "thread", "status": {"state": "working"}},
        })

    async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as http:
        peer = Peer("http://po", http, "specification", Specification)
        assert await peer.result("draft") is None
        assert requests == ["tasks/get", "tasks/get"]


@pytest.mark.integration
async def test_two_a2a_agents_revise_in_one_context_before_human_approval() -> None:
    settings = load_settings()
    db = Database(settings.database)
    ledger = Ledger(db)
    item = str(uuid4())
    remote = ProjectCard.model_validate({
        "id": item, "status": "Backlog", "content": {
            "id": item, "number": uuid4().int % 1_000_000_000, "title": "Sum",
            "body": "Match the larger scale.", "url": "https://example.com/",
            "repository": {"nameWithOwner": settings.github.repository},
        },
    })
    published: list[Specification] = []

    class Board(GitHub):
        async def board(self) -> tuple[ProjectField, list[ProjectCard]]:
            return ProjectField(id="field", options=[]), [remote]

        async def move(self, field: ProjectField, item_id: str, state: State) -> None:
            remote.status = state

        async def publish_specification(self, issue: Issue, specification: Specification) -> None:
            published.append(specification)

    draft = addition()
    draft.questions.append("Keep trailing zeros?")
    model = ScriptedModel(custom_output_args=draft.model_dump())
    po_agent: Agent[object, Specification] = Agent(model, output_type=Specification)
    po_store, dev_store = TaskStorage(db), TaskStorage(db, "review")
    po = agent_to_a2a(
        po_agent, storage=po_store, url="http://po/", name="PO", description="Specify",
        skills=[skill("specification", "Draft and revise")],
    )
    dev_agent: Agent[object, Question] = Agent(
        ScriptedModel(custom_output_args={"question": "Keep trailing zeros?"}), output_type=Question,
    )
    library = AsyncMock(spec=Library)
    library.search.return_value = []
    context = ""
    async with (
        db.pool, po.router.lifespan_context(po),
        httpx.AsyncClient(transport=httpx.ASGITransport(app=po)) as po_http,
    ):
        await db.migrate(Path("migrations"))
        owner = Peer("http://po", po_http, "specification", Specification)
        dev = review_app("http://dev", dev_store, owner, dev_agent)
        try:
            async with (
                dev.router.lifespan_context(dev),
                httpx.AsyncClient(transport=httpx.ASGITransport(app=dev)) as dev_http,
            ):
                reviewer = Peer("http://dev", dev_http, "review", Review)
                manager = Coordination(
                    Board(po_http, settings.github), ledger, owner, reviewer, library, settings.delivery,
                )
                assert await manager.specify() == 1
                card = await ledger.get(item)
                assert card and card.a2a_task_id and not card.review_task_id and not published
                initial = await owner.result(card.a2a_task_id)
                assert initial
                context = initial[0]
                assert await dev_store.load_task(card.a2a_task_id) is None
                revised = addition()
                revised.acceptance.append("Keep trailing zeros.")
                model.custom_output_args = revised.model_dump()
                assert await manager.specify() == 1
                updated = await ledger.get(item)
                assert updated and updated.review_task_id and updated.state == State.TO_REVIEW
                assert not updated.reviewed_hash and published == [revised]
                assert updated.detail and "Keep trailing zeros?" in updated.detail
                review = await reviewer.result(updated.review_task_id)
                assert review and review[0] == context and review[1].question == "Keep trailing zeros?"
                assert str(review[1].draft_id) == card.a2a_task_id
                assert await owner.result(str(review[1].revision_id)) == (context, revised)
                assert "Keep trailing zeros?" in str(await po_store.load_context(context))
                assert await dev_store.load_context(context) is None
                assert await manager.specify() == 0 and len(published) == 1
                invalid = await reviewer.submit("invalid", sender="manager", context=context)
                with pytest.raises(RuntimeError, match="Draft retrieval failed with ValueError"):
                    await reviewer.result(invalid)
                blocked = await ledger.transition(updated, State.BLOCKED)
                reset = await ledger.transition(blocked, State.BACKLOG)
                assert not reset.review_task_id and not reset.a2a_task_id and reset.spec is None
        finally:
            async with db.connection() as conn:
                await conn.execute("DELETE FROM outbox WHERE body->>'item_id' = %s", (item,))
                await conn.execute("DELETE FROM card_events WHERE item_id = %s", (item,))
                await conn.execute("DELETE FROM cards WHERE item_id = %s", (item,))
                await conn.execute("DELETE FROM a2a_tasks WHERE payload->>'context_id' = %s", (context,))
                await conn.execute("DELETE FROM a2a_contexts WHERE id = %s", (context,))


@pytest.mark.parametrize("succeeds", [True, False])
async def test_qa_advice_guides_one_retry_and_cannot_bypass_verification(succeeds: bool) -> None:
    settings = load_settings()
    card = Card(item_id="test", issue_number=12, state=State.CODING, spec=addition())
    qa = AsyncMock(spec=Peer)
    qa.submit.return_value = "qa-id"
    qa.result.return_value = ("chat", Repair(diagnosis="Wrong scale", correction="Preserve trailing zeros"))
    verifier = AsyncMock()
    verifier.inspect.side_effect = [
        Verification(False, "Pyright failed", "private diagnostic (reportReturnType)"),
        Verification(succeeds, "Second verification"),
    ]
    agent = AsyncMock()
    target = "src/penguin_calculator/operations.py"

    class Sandbox(Developer):
        async def _git(self, directory: Path, *args: str) -> str:
            if args[0] == "clone":
                module = directory / "repo" / target
                module.parent.mkdir(parents=True)
                module.write_text("value = 1")
            return target if args[0] == "diff" else "sha"

        async def _stage_sources(self, checkout: Path) -> None:
            pass

        async def _check_types(self, checkout: Path, verified: Verification) -> Verification:
            return verified

    worker = Sandbox(AsyncMock(spec=Ledger), agent, verifier, settings.delivery, settings.github, "", qa)
    if succeeds:
        assert target in (await worker.generate(card)).files
    else:
        with pytest.raises(CodeGenerationError):
            await worker.generate(card)
    assert agent.implement.await_count == verifier.inspect.await_count == 2
    qa.submit.assert_awaited_once()
    assert "private diagnostic" not in qa.submit.await_args.args[0]
    assert "reportReturnType" in qa.submit.await_args.args[0]
    assert "3.50" in qa.submit.await_args.args[0]
    assert "Preserve trailing zeros" in agent.implement.await_args_list[1].args[1]
    assert "Preserve trailing zeros" not in agent.implement.await_args_list[0].args[1]
