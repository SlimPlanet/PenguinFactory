import hashlib
import json

import httpx
import pytest
from pydantic import SecretStr, ValidationError

from penguin_factory.delivery.domain import (
    TRANSITIONS,
    CalculatorExample,
    Check,
    Specification,
    State,
    verdict,
)
from penguin_factory.delivery.github import GitHub, Issue
from penguin_factory.knowledge.domain import chunks, digest_of, extract
from penguin_factory.settings import KnowledgeSettings, load_settings


def test_all_states_are_named_and_human_review_is_required() -> None:
    assert set(TRANSITIONS) == set(State)
    assert State.READY not in TRANSITIONS[State.BACKLOG]
    assert State.READY in TRANSITIONS[State.TO_REVIEW]
    assert State.DONE in TRANSITIONS[State.REVIEW]
    assert not TRANSITIONS[State.DONE]


def proposal() -> Specification:
    return Specification(
        functional_need="Add two decimal strings", architecture=["Use Decimal"],
        non_functional=["Keyboard controls"], acceptance=["0.1 + 0.2 yields 0.3"],
        unit_tests=["0.1 + 0.2"], integration_tests=["Return a decimal string"],
        e2e_scenarios=["The screen shows 0.3"], success_conditions=["CI passes"],
        questions=[], references=["calculator-engineering.md v1 fragment 0"],
    )


def test_dor_has_required_test_categories_and_no_unanswered_questions() -> None:
    spec = proposal()
    assert spec.ready()
    assert not spec.model_copy(update={"questions": ["Which rounding mode?"]}).ready()
    assert not spec.model_copy(update={"integration_tests": []}).ready()
    assert not spec.model_copy(update={"references": [" "]}).ready()
    assert spec.fingerprint() in spec.issue_body("Request")
    assert Specification.model_validate_json(spec.model_dump_json()).fingerprint() == spec.fingerprint()


def test_invalid_decimal_acceptance_example_distinguishes_valid_operands() -> None:
    example = CalculatorExample(
        operation="add", left="abc", right="1.20", result=None, error="invalid_decimal",
    )
    assert CalculatorExample.model_validate_json(example.model_dump_json()) == example
    with pytest.raises(ValidationError, match="invalid_decimal"):
        CalculatorExample(operation="add", left="1.00", right="1.20", result=None, error="invalid_decimal")
    with pytest.raises(ValidationError, match="invalid_decimal"):
        CalculatorExample(operation="add", left="abc", right="1.20", result="2.20", error=None)


async def test_specification_reply_reconciles_and_revalidates_exact_content() -> None:
    settings = load_settings().github.model_copy(update={"token": SecretStr("test")})
    issue = Issue.model_validate({
        "id": "issue", "number": 1, "title": "Addition", "body": "Original brief", "url": "https://example.com",
        "repository": {"nameWithOwner": settings.repository},
    })
    specification = proposal()
    comments: list[dict[str, str]] = []

    def handle(request: httpx.Request) -> httpx.Response:
        if request.method == "PATCH" and request.url.path.endswith("/issues/1"):
            return httpx.Response(403)
        assert request.url.path.endswith("/issues/1/comments")
        if request.method == "GET":
            return httpx.Response(200, json=comments)
        assert request.method == "POST"
        comments.append(json.loads(request.content))
        return httpx.Response(201, json=comments[-1])

    async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as client:
        github = GitHub(client, settings)
        await github.publish_specification(issue, specification)
        await github.publish_specification(issue, specification)
        assert len(comments) == 1
        assert await github.specification_matches(issue, specification)
        comments[0]["body"] += "\nChanged after publication"
        assert not await github.specification_matches(issue, specification)


async def test_mcp_specification_uses_only_posts_and_reconciles_the_comment() -> None:
    settings = load_settings().github.model_copy(update={
        "token": SecretStr("test"), "mcp_enabled": True, "project_id": "test-project",
    })
    issue = Issue.model_validate({
        "id": "issue", "number": 1, "title": "Addition", "body": "Original brief", "url": "https://example.com",
        "repository": {"nameWithOwner": settings.repository},
    })
    specification = proposal()
    comments: list[dict[str, str]] = []

    def handle(request: httpx.Request) -> httpx.Response:
        assert request.method == "POST" and request.url.host == "api.githubcopilot.com"
        payload = json.loads(request.content)
        method = payload["method"]
        if method == "initialize":
            data = {"id": 1, "result": {"protocolVersion": "2025-03-26"}}
            return httpx.Response(200, headers={"MCP-Session-Id": "test"}, json=data)
        assert request.headers["MCP-Session-Id"] == "test"
        if method == "notifications/initialized":
            return httpx.Response(202)
        assert method == "tools/call"
        name, arguments = payload["params"]["name"], payload["params"]["arguments"]
        assert arguments["issue_number"] == issue.number
        if name == "add_issue_comment":
            comments.append({"body": arguments["body"]})
            data = {"id": 7}
        else:
            assert name == "issue_read" and arguments["method"] == "get_comments"
            data = comments
        encoded = json.dumps({"id": 2, "result": {"content": [{"type": "text", "text": json.dumps(data)}]}})
        return httpx.Response(200, headers={"Content-Type": "text/event-stream"}, text=f"data: {encoded}\n\n")

    async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as client:
        github = GitHub(client, settings)
        await github.publish_specification(issue, specification)
        await github.publish_specification(issue, specification)
        assert comments == [{"body": specification.issue_body(issue.brief)}]
        assert await github.specification_matches(issue, specification)
        message = "Le gestionnaire a mis le développement en file d’attente."
        event = {"issue_number": issue.number, "notification_id": "test-event", "previous_state": "Ready",
                 "state": "Queued", "message": message}
        await github.notify_activity(event)
        await github.notify_activity(event)
        assert len(comments) == 2
        assert comments[1]["body"].startswith("**Ready → Queued**\n\n" + message)


async def test_mcp_publication_recognises_only_the_verified_commit() -> None:
    settings = load_settings().github.model_copy(update={"token": SecretStr("test"), "mcp_enabled": True})
    base = "a" * 40
    head = "b" * 40
    source = "result = 1\n"
    path = "src/operation.py"
    digest = hashlib.sha1(f"blob {len(source)}\0{source}".encode(), usedforsecurity=False).hexdigest()
    commit = {"parents": [{"sha": base}], "files": [{"filename": path, "sha": digest, "status": "modified"}]}

    def handle(request: httpx.Request) -> httpx.Response:
        assert request.method == "GET"
        if request.url.path.endswith("/git/ref/heads/feature"):
            return httpx.Response(200, json={"object": {"sha": head}})
        assert request.url.path.endswith(f"/commits/{head}")
        return httpx.Response(200, json=commit)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as client:
        github = GitHub(client, settings)
        assert await github.publish_sources("feature", base, {path: source}, "Commit") == head
        with pytest.raises(RuntimeError, match="does not match"):
            await github.publish_sources("feature", base, {path: "unexpected\n"}, "Commit")


async def test_commit_metadata_recheck_requires_the_same_tree_and_parents() -> None:
    settings = load_settings().github.model_copy(update={"token": SecretStr("test")})
    identity = {"commit": {"tree": {"sha": "tree"}}, "parents": [{"sha": "base"}]}
    copies = {
        "original": identity,
        "signed": identity,
        "changed": {**identity, "commit": {"tree": {"sha": "different"}}},
        "rebased": {**identity, "parents": [{"sha": "different"}]},
    }

    def handle(request: httpx.Request) -> httpx.Response:
        assert request.method == "GET"
        return httpx.Response(200, json=copies[request.url.path.rsplit("/", 1)[-1]])

    async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as client:
        github = GitHub(client, settings)
        assert await github.same_commit_content("original", "signed")
        assert not await github.same_commit_content("original", "changed")
        assert not await github.same_commit_content("original", "rebased")


@pytest.mark.parametrize(("status", "conclusion", "expected"), [
    ("completed", "success", "passed"),
    ("completed", "cancelled", "failed"),
    ("completed", "failure", "failed"),
    ("completed", "skipped", "failed"),
    ("in_progress", None, "waiting"),
])
def test_done_gate_is_based_on_real_ci_conclusions(
    status: str, conclusion: str | None, expected: str,
) -> None:
    result = Check(name="verify", status=status, conclusion=conclusion, app={"slug": "github-actions"})
    assert verdict([result], ("verify",)) == expected
    assert verdict([result], ("verify", "acceptance")) == "waiting"


def test_another_app_cannot_satisfy_the_ci_gate() -> None:
    run = Check(name="verify", status="completed", conclusion="success", app={"slug": "another-app"})
    assert verdict([run], ("verify",)) == "waiting"


def test_chunk_overlap_preserves_a_short_final_window() -> None:
    assert chunks("a   b\nc d e f g h", 4, 1) == ["a b c d", "d e f g", "g h"]
    assert chunks("a b c d", 4, 1) == ["a b c d"]
    assert chunks("", 4, 1) == []


@pytest.mark.parametrize(("size", "overlap"), [(0, 0), (3, 3), (3, -1)])
def test_chunking_rejects_nonprogressing_configuration(size: int, overlap: int) -> None:
    with pytest.raises(ValueError):
        chunks("rules", size, overlap)


def test_document_types_and_content_hashes() -> None:
    data = b"\xef\xbb\xbfengineering"
    assert extract("rules.md", data) == "engineering"
    assert digest_of(data) != digest_of(b"engineering")
    with pytest.raises(ValueError, match="Choose PDF"):
        extract("rules.docx", data)


def test_real_yaml_loads_strict_settings() -> None:
    settings = load_settings()
    invalid = settings.knowledge.model_dump()
    invalid["overlap_words"] = settings.knowledge.chunk_words
    with pytest.raises(ValidationError):
        KnowledgeSettings.model_validate(invalid)
    with pytest.raises(ValidationError):
        KnowledgeSettings.model_validate({**settings.knowledge.model_dump(), "unknown_key": True})
