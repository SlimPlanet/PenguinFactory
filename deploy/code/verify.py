"""Run preapproved acceptance examples against a separate calculator process."""
import json
import subprocess
import sys
import time
from tempfile import TemporaryFile

import httpx


def main_verify() -> None:
    examples = json.load(sys.stdin)
    assert examples, "At least one independently evaluated acceptance example is required"
    lint = subprocess.run(
        ["/verifier/.venv/bin/ruff", "check", "--no-cache", "--output-format", "concise", "src"],
        cwd="/candidate", check=False, capture_output=True, text=True, timeout=30,
    )
    if lint.returncode:
        raise SystemExit(f"VERIFIER_LINT\n{lint.stdout[-3000:]}\n{lint.stderr[-500:]}")
    with TemporaryFile() as logs:
        verify_http(examples, logs)


def verify_http(examples, logs) -> None:
    server = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "penguin_calculator.app:main", "--factory", "--app-dir", "src",
         "--host", "127.0.0.1", "--port", "8000"],
        cwd="/candidate",
        env={"PATH": "/verifier/.venv/bin:/usr/bin", "PYTHONDONTWRITEBYTECODE": "1"},
        stdin=subprocess.DEVNULL, stdout=logs, stderr=logs,
    )
    try:
        with httpx.Client(base_url="http://127.0.0.1:8000", timeout=5) as client:
            for _ in range(50):
                if server.poll() is not None:
                    logs.seek(max(0, logs.tell() - 1500))
                    raise SystemExit(f"VERIFIER_STARTUP\n{logs.read(1500).decode(errors='replace')}")
                try:
                    if client.get("/api/health").is_success:
                        break
                except httpx.TransportError:
                    pass
                time.sleep(0.1)
            else:
                raise TimeoutError("The candidate server never became ready")
            for index, example in enumerate(examples, start=1):
                response = client.post("/api/calculate", json={
                    "operation": example["operation"],
                    "left": example["left"],
                    "right": example["right"],
                })
                expected = ({"detail": {"code": example["error"]}} if example["error"]
                            else {"result": example["result"]})
                status = 422 if example["error"] else 200
                try:
                    body = response.json()
                except ValueError:
                    body = None
                result = body if isinstance(body, dict) else {}
                detail = result.get("detail")
                actual = ({"detail": {"code": detail.get("code") if isinstance(detail, dict) else None}}
                          if example["error"] else {"result": result.get("result")})
                if response.status_code != status or actual != expected:
                    raise SystemExit(f"VERIFIER_HTTP case {index}: expected {status} {expected}; "
                                     f"received {response.status_code} {str(body)[:200]}")
    finally:
        server.terminate()
        try:
            server.wait(timeout=5)
        except subprocess.TimeoutExpired:
            server.kill()
            server.wait()


if __name__ == "__main__":
    main_verify()
