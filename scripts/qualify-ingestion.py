"""Measure a real document through the native SlimFaaS queue and pgvector."""
import argparse
import asyncio
import json
import time
from pathlib import Path
from uuid import uuid4

import httpx


async def qualify(gateway: str, fixture: Path, output: Path) -> None:
    start = time.monotonic()
    report: dict[str, object] = {"fixture_bytes": fixture.stat().st_size}
    samples: list[dict[str, object]] = []
    report["samples"] = samples
    base = f"{gateway}/function/api/api"
    async with httpx.AsyncClient(timeout=45) as client:
        key = None
        try:
            response = await client.post(f"{base}/documents", files={
                "file": (f"ingestion-{uuid4().hex[:8]}.md", fixture.read_bytes(), "text/markdown"),
            })
            response.raise_for_status()
            key = response.json()["id"]
            report["document_id"] = key
            while time.monotonic() - start < 300:
                tick = await client.post(f"{gateway}/function/manager/tick")
                tick.raise_for_status()
                documents = (await client.get(f"{base}/documents")).json()
                doc = next(item for item in documents if item["id"] == key)
                functions = (await client.get(f"{gateway}/status-functions")).json()
                embed = next(item for item in functions if item["Name"] == "embedding")
                metrics = (await client.get(f"{gateway}/metrics")).text
                evidence = [line for line in metrics.splitlines()
                            if "embedding" in line and "slimfaas_function_queue_" in line]
                samples.append({"seconds": time.monotonic() - start, "embedding": embed,
                                "indexed": doc["indexed"], "fragments": doc["fragments"],
                                "queue_metrics": evidence[:30]})
                if doc["parse_error"]:
                    raise ValueError(doc["parse_error"])
                if doc["parsed"] and doc["indexed"] == doc["fragments"] > 0:
                    report["seconds"] = time.monotonic() - start
                    report["fragments"] = doc["fragments"]
                    report["peak_ready_replicas"] = max(
                        int(sample["embedding"]["NumberReady"]) for sample in samples
                    )
                    report["fragments_per_second_end_to_end"] = doc["fragments"] / report["seconds"]
                    break
                await asyncio.sleep(2)
            else:
                raise TimeoutError("Ingestion did not complete")
        finally:
            output.parent.mkdir(exist_ok=True, parents=True)
            output.write_text(json.dumps(report, indent=2) + "\n")
            if key:
                await client.delete(f"{base}/documents/{key}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gateway", required=True)
    parser.add_argument("--fixture", type=Path, required=True)
    parser.add_argument("--generate", action="store_true")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.generate and not args.fixture.exists():
        args.fixture.parent.mkdir(exist_ok=True, parents=True)
        with args.fixture.open("w") as fixture:
            for index in range(11000):
                fixture.write(
                    f"## Rule {index:05d}\n"
                    f"Case {index:05d} verifies decimal character parsing, signed results, "
                    "input validation, traceable acceptance coverage, and the repository review checklist.\n\n"
                )
    asyncio.run(qualify(args.gateway.rstrip("/"), args.fixture, args.output))


if __name__ == "__main__":
    main()
