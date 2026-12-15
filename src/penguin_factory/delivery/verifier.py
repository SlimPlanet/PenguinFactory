"""Bridge an approved calculation to a network-isolated, local Docker verifier."""

import asyncio
import os
import sys
from dataclasses import asdict
from pathlib import Path, PurePosixPath
from tempfile import TemporaryDirectory

import httpx
from pydantic import BaseModel, Field, TypeAdapter

from ..settings import DeliverySettings, load_settings
from .developer import ContainerVerifier, Verification
from .domain import CalculatorExample

MAX_BYTES = 2 * 1024 * 1024


class Candidate(BaseModel):
    files: dict[str, str] = Field(min_length=1, max_length=128)
    examples: list[CalculatorExample] = Field(min_length=1, max_length=12)

    def materialize(self, root: Path) -> None:
        for name, content in self.files.items():
            path = PurePosixPath(name)
            if (
                path.is_absolute()
                or ".." in path.parts
                or "\\" in name
                or str(path) != name
                or not (name == "settings.yaml" or name.startswith("src/") and name.endswith(".py"))
            ):
                raise ValueError("Invalid candidate path")
            target = root / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content)


class RemoteVerifier:
    def __init__(self, base: str, timeout: int):
        self.base = base
        self.timeout = timeout

    async def inspect(self, checkout: Path, examples: list[CalculatorExample]) -> Verification:
        files: dict[str, str] = {}
        for file in [checkout / "settings.yaml", *(checkout / "src").rglob("*.py")]:
            if file.is_symlink() or not file.resolve().is_relative_to(checkout):
                raise ValueError("Unsafe path")
            files[file.relative_to(checkout).as_posix()] = file.read_text()
        body = Candidate(files=files, examples=examples).model_dump_json().encode()
        if len(body) > MAX_BYTES:
            raise ValueError("Candidate too large")
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            response = await client.post(
                f"{self.base}/function/penguin-verifier/verify",
                content=body,
                headers={"Content-Type": "application/json"},
            )
            response.raise_for_status()
            return TypeAdapter(Verification).validate_json(response.content)


def local_verifier(settings: DeliverySettings) -> ContainerVerifier:
    env = {"PATH": os.environ.get("PATH", os.defpath)}
    if host := settings.container_host or os.environ.get("DOCKER_HOST"):
        env["DOCKER_HOST"] = host
    return ContainerVerifier(settings, env)


async def serve(url: str) -> None:
    from slimfaas_client import (  # pyright: ignore[reportMissingTypeStubs]
        FunctionVisibility,
        SlimFaasClient,
        SlimFaasClientConfig,
        SyncRequest,
    )

    verifier = local_verifier(load_settings().delivery)
    config = SlimFaasClientConfig(
        function_name="penguin-verifier",
        default_visibility=FunctionVisibility.PRIVATE,
        number_parallel_request=1,
        number_parallel_request_per_pod=1,
    )

    async def handle(req: SyncRequest) -> None:
        try:
            if req.method != "POST" or req.path.strip("/") != "verify":
                raise ValueError("Invalid route")
            raw = bytearray()
            async for chunk in req.body:
                raw.extend(chunk)
                if len(raw) > MAX_BYTES:
                    raise ValueError("Oversized request")
            candidate = Candidate.model_validate_json(raw)
            with TemporaryDirectory(prefix="penguin-verify-") as work:
                checkout = Path(work) / "candidate"
                candidate.materialize(checkout)
                result = await verifier.inspect(checkout, candidate.examples)
        except ValueError:
            await req.response.start(400)
        else:
            import json

            await req.response.start(200, {"Content-Type": ["application/json"]})
            await req.response.write(json.dumps(asdict(result)).encode())
        await req.response.complete()

    async with SlimFaasClient(url, config) as client:
        client.on_sync_request(handle)
        await client.run_forever()


if __name__ == "__main__":
    asyncio.run(serve(sys.argv[1]))
