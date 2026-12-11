"""Compare standalone and SlimFaaS-managed llama.cpp after a fixed idle interval."""

import argparse
import json
import os
import platform
import socket
import statistics
import subprocess
import time
from pathlib import Path

import httpx
import yaml
from qualify import deployment, process_snapshot


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gateway", default="http://127.0.0.1:8420")
    parser.add_argument("--output", type=Path, default=Path(".local/evidence/idle.json"))
    args = parser.parse_args()
    gateway = args.gateway.rstrip("/")
    root = Path(__file__).resolve().parents[1]
    config = yaml.safe_load((root / "deploy/local/slimfaas.local.yaml").read_text())
    template = config["functions"]["llm"]["command"]
    llama = os.environ.get("PENGUIN_LLAMA", str(root / ".local/llama/llama-b13171/llama-server"))
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    command = [part.replace("${PENGUIN_LLAMA}", llama).replace("{port}", str(port)) for part in template]
    body = {
        "model": "qwen3-4b", "max_tokens": 16, "temperature": 0,
        "messages": [{"role": "user", "content": "What is 4 + 8? Give only the integer."}],
    }
    args.output.parent.mkdir(exist_ok=True, parents=True)
    log_path = args.output.with_suffix(".llama.log")
    with httpx.Client(timeout=40, trust_env=False) as client, log_path.open("wb") as log:
        result = client.post(f"{gateway}/function/llm/v1/chat/completions", json=body)
        result.raise_for_status()
        if result.json()["choices"][0]["message"]["content"].strip() != "12":
            raise RuntimeError("Unexpected answer from the SlimFaaS deployment")
        gateway_idle_start = time.monotonic()
        with subprocess.Popen(command, cwd=root, stdout=log, stderr=subprocess.STDOUT) as baseline:
            try:
                url = f"http://127.0.0.1:{port}"
                for _ in range(120):
                    if baseline.poll() is not None:
                        raise RuntimeError(f"Standalone llama.cpp exited. See {log_path}")
                    try:
                        if client.get(f"{url}/health", timeout=1).status_code == 200:
                            break
                    except httpx.TransportError:
                        pass
                    time.sleep(1)
                else:
                    raise TimeoutError(f"Standalone llama.cpp did not get ready. See {log_path}")
                result = client.post(f"{url}/v1/chat/completions", json=body)
                result.raise_for_status()
                if result.json()["choices"][0]["message"]["content"].strip() != "12":
                    raise RuntimeError("Unexpected answer from standalone llama.cpp")
                baseline_idle_start = time.monotonic()
                time.sleep(60)
                first_sample = time.monotonic()
                rss_samples = []
                cpu_samples = []
                for _ in range(5):
                    records = process_snapshot()
                    if len(records) != 1 or records[0]["pid"] != baseline.pid:
                        raise RuntimeError("Expected only the standalone model process after 60 seconds")
                    rss_samples.append(records[0]["rss_bytes"] / 2**20)
                    cpu_samples.append(records[0]["cpu_pct"])
                    time.sleep(1)
                status = deployment(gateway, "llm")
                if status["NumberReady"] or status["NumberRequested"]:
                    raise RuntimeError("SlimFaaS still shows model replicas after the idle window")
            finally:
                baseline.terminate()
                try:
                    baseline.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    baseline.kill()
    report = {
        "platform": platform.platform(), "model": "Qwen3-4B Q4_K_M",
        "scope": "llama.cpp process RSS and CPU, excluding gateway, system page cache and power draw",
        "baseline_idle_at_first_sample_seconds": round(first_sample - baseline_idle_start, 1),
        "slimfaas_idle_at_first_sample_seconds": round(first_sample - gateway_idle_start, 1),
        "samples": len(rss_samples),
        "always_on": {
            "replicas": 1, "median_rss_mib": round(statistics.median(rss_samples), 2),
            "max_cpu_percent": max(cpu_samples),
        },
        "slimfaas": {
            "requested": status["NumberRequested"], "ready": status["NumberReady"], "model_rss_mib": 0,
        },
    }
    args.output.write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    main()
