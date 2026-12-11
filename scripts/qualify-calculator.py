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
    "Implement only the decimal addition feature in this calculator starter. "
    "Find the FastAPI app, preserve its health route and configuration, and add POST /api/calculate. "
    "It receives a JSON object with operation='add', left and right as decimal strings. "
    "It returns the result as a JSON string under the result key. Use Python Decimal and maintain "
    "the output scale, for example 0.1 plus 0.2 is '0.3' and -2.5 plus 0.5 is '-2.0'. "
    "Leave workflows and tests untouched. Read src/penguin_calculator/app.py. Use replace_source_text "
    "to insert a Pydantic request model before create_app. Use replace_source_text again to add the "
    "route inside create_app, immediately before the single line '    if settings.frontend.is_dir():'. "
    "Keep this anchor and the static mount intact. The JSON body binds to the request model."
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
