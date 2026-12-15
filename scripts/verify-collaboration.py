"""Exercise the three A2A peers through SlimFaas without writing to GitHub."""
import argparse
import asyncio
import json
from pathlib import Path

import httpx

from penguin_factory.agents.a2a import Peer
from penguin_factory.agents.collaboration import Repair, Review
from penguin_factory.delivery.coordination import reconcile_specification
from penguin_factory.delivery.domain import Specification


async def exercise(base: str) -> None:
    rules = Path("workshop/fixtures/calculator-engineering.md").read_text()
    brief = (
        "Implement only decimal addition. Preserve the larger input scale including trailing zeros. "
        "Examples for add: 0.1 + 0.2 = 0.3, 1.20 + 2.3 = 3.50, -2.5 + 0.5 = -2.0. "
        "abc + 1 gives HTTP 422 invalid_decimal. Cite calculator-engineering.md v1 fragment 0."
    )
    async with (
        httpx.AsyncClient(timeout=240) as po_http,
        httpx.AsyncClient(timeout=240) as dev_http,
        httpx.AsyncClient(timeout=240) as qa_http,
    ):
        po = Peer(f"{base}/function/penguin-po/a2a", po_http, "specification", Specification)
        dev = Peer(f"{base}/function/penguin-dev/a2a", dev_http, "review", Review)
        qa = Peer(f"{base}/function/penguin-qa/a2a", qa_http, "repair", Repair)
        draft_id = await po.submit(
            f"Feature: Addition\nBrief: {brief}\nProject rules:\n"
            f"calculator-engineering.md v1 fragment 0: {rules}",
            sender="manager",
        )
        initial = await po.result(draft_id)
        assert initial
        context, draft = initial
        print("PO draft", draft_id, context, flush=True)
        review_id = await dev.submit(draft_id, sender="manager", context=context)
        result = await dev.result(review_id)
        assert result and result[0] == context
        review = result[1]
        assert str(review.draft_id) == draft_id and review.revision_id != review.draft_id
        print("Developer question", review_id, review.question, flush=True)
        answer = await po.result(str(review.revision_id))
        assert answer and answer[0] == context
        proposal = reconcile_specification(draft, answer[1])
        print("PO revision", review.revision_id, "examples", len(proposal.calculator_examples),
              "open questions", proposal.questions, flush=True)
        # Deliberately fail one case to demonstrate QA without publishing a faulty candidate.
        failure = {
            "failure": "HTTP case 1 failed", "case_number": 1, "actual_result": "3.5",
            "expected_status": 200, "actual_status": 200,
            "approved_examples": [
                {"operation": "add", "left": "1.20", "right": "2.3", "result": "3.50", "error": None},
            ],
        }
        qa_id = await qa.submit(json.dumps(failure), sender="developer")
        advice = await qa.result(qa_id)
        assert advice and advice[1].correction.strip()
        print("QA correction", qa_id, advice[1].correction)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gateway", default="http://127.0.0.1:8420")
    asyncio.run(exercise(parser.parse_args().gateway.rstrip("/")))
