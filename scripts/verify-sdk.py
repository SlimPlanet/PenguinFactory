"""Qualify a real automatic Copilot SDK edit using the configured local model."""
import asyncio
import hashlib
import json
import os
import time
from pathlib import Path
from tempfile import TemporaryDirectory

from penguin_factory.delivery.developer import CopilotSDK
from penguin_factory.settings import load_settings


async def main() -> None:
    config = load_settings()
    agent = CopilotSDK(config, os.environ.get("PATH", os.defpath))
    with TemporaryDirectory(prefix="penguin-sdk-qualification-") as work:
        checkout = Path(work).resolve()
        target = checkout / "src/penguin_calculator/sdk_check.py"
        start = time.monotonic()
        await agent.implement(checkout, (
            "Use write_source_file to create src/penguin_calculator/sdk_check.py. "
            "Write exactly this Python assignment and a newline: WORKSHOP_CHECK = 12"
        ))
        actual = target.read_bytes()
        assert actual.strip() == b"WORKSHOP_CHECK = 12", "Unexpected SDK-generated file"
        print(json.dumps({
            "model": config.models.llm_name, "permission_mode": "allow-all",
            "bytes_written": len(actual), "sha256": hashlib.sha256(actual).hexdigest(),
            "elapsed_seconds": time.monotonic() - start,
        }))


if __name__ == "__main__":
    asyncio.run(main())
