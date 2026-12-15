"""Single-use code generator. Only the Manager can publish its verified output."""

import asyncio
import os
import signal
import sys
from uuid import UUID

from psycopg.types.json import Jsonb

from ..database import Database
from ..settings import load_settings
from .developer import CodeGenerationError, CopilotSDK, Developer, Verifier
from .storage import Ledger
from .verifier import RemoteVerifier, local_verifier


async def generate(run: UUID, repository: str, branch: str) -> None:
    settings = load_settings()
    git = settings.github.model_validate(
        {
            **settings.github.model_dump(),
            "repository": repository,
            "default_branch": branch,
            "token": None,
        }
    )
    path = os.environ.get("PATH", os.defpath)
    db = Database(settings.database)
    ledger = Ledger(db)
    verifier: Verifier = (
        RemoteVerifier(settings.gateway.base_url, settings.delivery.code_timeout)
        if settings.delivery.remote_verifier
        else local_verifier(settings.delivery)
    )
    developer = Developer(ledger, CopilotSDK(settings, path), verifier, settings.delivery, git, path)
    async with db.pool:
        async with db.connection() as conn:
            row = await (
                await conn.execute(
                    """UPDATE development_runs SET status = 'running', started_at = now(), diagnostic = NULL
                   WHERE id = %s AND status = 'submitted' RETURNING item_id, reviewed_hash""",
                    (run,),
                )
            ).fetchone()
        if not row:
            print("Duplicate or cancelled attempt. Exiting.", flush=True)
            return
        try:
            card = await ledger.get(row["item_id"])
            if (
                not card
                or not card.spec
                or not card.spec.calculator_examples
                or card.reviewed_hash != row["reviewed_hash"]
                or card.spec.fingerprint() != card.reviewed_hash
            ):
                raise ValueError("Approval mismatch")
            print(f"Generating candidate for issue #{card.issue_number}, attempt {run}", flush=True)
            sources = await developer.generate(card)
            async with db.connection() as conn:
                result = await conn.execute(
                    """UPDATE development_runs SET status = 'verified', sources = %s
                       WHERE id = %s AND status = 'running'""",
                    (Jsonb(sources.model_dump()), run),
                )
            print("Candidate verified" if result.rowcount else "Attempt cancelled", flush=True)
        except Exception as error:
            reason = str(error) if isinstance(error, CodeGenerationError) else type(error).__name__
            async with db.connection() as conn:
                await conn.execute(
                    "UPDATE development_runs SET diagnostic = %s WHERE id = %s AND status = 'running'",
                    (reason, run),
                )
            raise SystemExit(f"Development failed: {reason}") from None


async def main() -> None:
    task = asyncio.create_task(generate(UUID(sys.argv[1]), sys.argv[2], sys.argv[3]))
    asyncio.get_running_loop().add_signal_handler(signal.SIGTERM, task.cancel)
    await task


if __name__ == "__main__":
    for key in ("PENGUIN__GITHUB__TOKEN", "GITHUB_TOKEN", "GH_TOKEN"):
        os.environ.pop(key, None)
    asyncio.run(main())
