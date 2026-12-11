"""Requeue an approved Calculator card that failed before publishing a branch."""

import argparse
import asyncio
import ssl

import httpx
import truststore

from penguin_factory.database import Database
from penguin_factory.delivery.domain import State
from penguin_factory.delivery.github import GitHub
from penguin_factory.delivery.storage import Ledger
from penguin_factory.settings import load_settings


async def retry(issue_number: int) -> None:
    settings = load_settings()
    db = Database(settings.database)
    ledger = Ledger(db)
    trust = truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    async with httpx.AsyncClient(verify=trust) as http:
        github = GitHub(http, settings.github)
        if not github.configured:
            raise SystemExit("Configure the project's GitHub credential before retrying")
        field, board = await github.board()
        remote = next((item for item in board if item.content.number == issue_number), None)
        if remote is None or remote.status not in {State.FAILED, State.CODING}:
            raise SystemExit("The issue must be Failed or interrupted in Coding on the configured project")
        await db.pool.open(wait=True)
        try:
            async with ledger.lock(remote.id) as held:
                if not held:
                    raise SystemExit("A worker is still processing the card")
                card = await ledger.get(remote.id)
                if card is None or card.spec is None:
                    raise SystemExit("The approved specification is missing")
                if not await github.specification_matches(remote.content, card.spec):
                    raise SystemExit("The approved specification is missing or has changed")
                fingerprint = card.spec.fingerprint()
                branch = github.feature_branch(issue_number)
                if await github.branch_exists(branch) or await github.pull_for_branch(branch):
                    raise SystemExit("Reconcile the existing branch or pull request before retrying")
                if card.state in {State.FAILED, State.CODING}:
                    card = await ledger.retry_development(card)
                if card.state != State.READY or card.reviewed_hash != fingerprint:
                    raise SystemExit("The card has no valid pending development retry")
                await github.move(field, remote.id, State.READY)
                print(f"Issue #{issue_number} returned to Ready with its reviewed specification")
        finally:
            await db.pool.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("issue", type=int)
    asyncio.run(retry(parser.parse_args().issue))
