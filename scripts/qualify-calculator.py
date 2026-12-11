"""Generate decimal addition in an isolated checkout and run independent checks."""
import argparse
import asyncio
import json
import os
import subprocess
import time
from pathlib import Path
from tempfile import TemporaryDirectory

from penguin_factory.delivery.developer import ContainerVerifier, CopilotSDK
from penguin_factory.delivery.domain import CalculatorExample
from penguin_factory.settings import load_settings

EXAMPLES = [
    CalculatorExample(operation="add", left="0.1", right="0.2", result="0.3", error=None),
    CalculatorExample(operation="add", left="-2.5", right="0.5", result="-2.0", error=None),
    CalculatorExample(operation="add", left="123456789012345", right="1", result="123456789012346", error=None),
]

PROMPT = (
    "Implement only decimal addition. Read src/penguin_calculator/operations.py and write that file. "
    "Keep router = APIRouter(). Register POST /api/calculate with this router. Define a typed "
    "Pydantic JSON body with operation, left, and right string fields. Use Decimal for addition "
    "and return the exact scaled sum as a string under the result key. Acceptance examples are "
    "0.1 plus 0.2 gives '0.3' and -2.5 plus 0.5 gives '-2.0'. Call write_source_file to implement "
    "the entire operations module. Do not edit other files."
)


async def qualify(starter: Path, evidence: Path, repair: Path | None) -> None:
    config = load_settings()
    execution_path = os.environ.get("PATH", os.defpath)
    runner = CopilotSDK(config, execution_path)
    environment = {"PATH": execution_path}
    if config.delivery.container_host:
        environment["DOCKER_HOST"] = config.delivery.container_host
    verifier = ContainerVerifier(config.delivery, environment)
    evidence.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix="penguin-calculator-qualification-") as directory:
        checkout = Path(directory).resolve() / "repo"
        subprocess.run(["git", "clone", "--quiet", "--no-local", str(starter.resolve()), str(checkout)],
                       check=True)
        started = time.monotonic()
        prompt = PROMPT
        if repair is not None:
            subprocess.run(["git", "-C", str(checkout), "apply", str(repair.resolve())], check=True)
            prompt += (
                " The previous candidate failed the independent verifier. The calculate endpoint was "
                "decorated with @app.post at module level, where app is undefined. Place the route "
                "inside create_app before mounting static files. Define a typed Pydantic request "
                "body containing operation, left, and right. Restore the original static mount."
            )
        await runner.implement(checkout, prompt)
        subprocess.run(["git", "-C", str(checkout), "add", "--", "src", "frontend/src"], check=True)
        changes = subprocess.run(
            ["git", "-C", str(checkout), "diff", "--cached", "--", "src", "frontend/src"],
            capture_output=True, check=True, text=True,
        ).stdout
        assert changes, "The Copilot SDK did not change calculator sources"
        (evidence / "generated.diff").write_text(changes)
        passed = await verifier.verify(checkout, EXAMPLES)
        summary = {
            "model": config.models.llm_name, "verified": passed,
            "acceptance_examples": len(EXAMPLES), "elapsed_seconds": time.monotonic() - started,
        }
        (evidence / "result.json").write_text(json.dumps(summary, indent=2) + "\n")
        print(json.dumps(summary))
        assert passed, "The independently run calculator acceptance contract failed"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--starter", type=Path, required=True)
    parser.add_argument("--evidence", type=Path, required=True)
    parser.add_argument("--repair", type=Path)
    args = parser.parse_args()
    asyncio.run(qualify(args.starter, args.evidence, args.repair))


if __name__ == "__main__":
    main()
