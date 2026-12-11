"""Run preapproved acceptance examples against a separate calculator process."""
import json
import subprocess
import sys
import time

import httpx


def main_verify() -> None:
    examples = json.load(sys.stdin)
    assert examples, "At least one independently evaluated acceptance example is required"
    server = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "penguin_calculator.app:main", "--factory", "--app-dir", "src",
         "--host", "127.0.0.1", "--port", "8000"],
        cwd="/candidate",
        env={"PATH": "/verifier/.venv/bin:/usr/bin", "PYTHONDONTWRITEBYTECODE": "1"},
        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    try:
        with httpx.Client(base_url="http://127.0.0.1:8000", timeout=5) as client:
            for _ in range(50):
                if server.poll() is not None:
                    raise RuntimeError("The candidate server could not start")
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
                if example["error"]:
                    assert response.status_code == 422, index
                    assert isinstance(response.json().get("detail"), dict), index
                    assert response.json()["detail"].get("code") == example["error"], index
                else:
                    assert response.status_code == 200, index
                    assert response.json().get("result") == example["result"], index
    finally:
        server.terminate()
        try:
            server.wait(timeout=5)
        except subprocess.TimeoutExpired:
            server.kill()
            server.wait()


if __name__ == "__main__":
    main_verify()
