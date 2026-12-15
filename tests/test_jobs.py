import json
from pathlib import Path
from uuid import UUID, uuid4

import httpx
import pytest

from penguin_factory.delivery.domain import CalculatorExample
from penguin_factory.delivery.verifier import Candidate
from penguin_factory.gateway import Gateway
from penguin_factory.settings import load_settings


async def test_job_lifecycle_and_stream_receipt() -> None:
    attempt = uuid4()
    accepted: list[dict[str, str]] = []

    def handle(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/publish-stream/penguin-activity/card":
            assert request.headers["SlimFaas-Idempotency-Key"] == "event:card:7"
            assert json.loads(request.content) == {"item_id": "card"}
            return httpx.Response(202, json={"MessageId": "e1"})
        if request.method == "POST":
            assert request.url.path == "/job/penguin-developer"
            assert json.loads(request.content) == {"Args": [str(attempt), "owner/repo", "main"]}
            accepted.append({"Id": "job-1", "Status": "Running"})
            return httpx.Response(202, json={"Id": "job-1"})
        if request.method == "DELETE":
            assert request.url.path == "/job/penguin-developer/job-1"
            accepted.clear()
            return httpx.Response(200)
        return httpx.Response(200, json=accepted)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as client:
        gateway = Gateway(load_settings().gateway, client)
        job = await gateway.submit_code(attempt, "owner/repo", "main")
        assert await gateway.code_status() == {job: "Running"}
        await gateway.stop_code(job)
        assert not await gateway.code_status()
        for _ in range(2):
            await gateway.publish("penguin-activity", "card", {"item_id": "card"}, "event:card:7")


async def test_no_execution_without_job_receipt() -> None:
    async with httpx.AsyncClient(transport=httpx.MockTransport(
        lambda _: httpx.Response(202, json={})
    )) as client:
        with pytest.raises(RuntimeError, match="receipt"):
            await Gateway(load_settings().gateway, client).submit_code(UUID(int=0), "owner/repo", "main")


@pytest.mark.parametrize("filename", ["../outside.py", "/root/a.py", "src/../file.py", ".git/config",
                                      "src/link.sh", "tests/mock.py", "src/..\\settings.py"])
def test_worker_rejects_non_source_paths(tmp_path: Path, filename: str) -> None:
    candidate = Candidate(files={filename: "x"}, examples=[
        CalculatorExample(operation="add", left="1", right="2", result="3", error=None),
    ])
    with pytest.raises(ValueError):
        candidate.materialize(tmp_path)
