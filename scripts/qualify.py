"""Exercise the local OpenAI-compatible endpoint and record measured observations."""
import argparse
import concurrent.futures
import json
import platform
import subprocess
import threading
import time
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


def call(url: str, payload: dict[str, Any] | None = None) -> Any:
    data = json.dumps(payload).encode() if payload is not None else None
    request = Request(url, data=data, headers={"Content-Type": "application/json"})
    with urlopen(request, timeout=220) as response:
        return json.load(response)


def deployment(gateway: str, name: str) -> dict[str, Any]:
    rows = call(f"{gateway}/status-functions")
    return next(row for row in rows if row["Name"] == name)


def process_snapshot() -> list[dict[str, Any]]:
    output = subprocess.check_output(["ps", "-ax", "-o", "pid=,rss=,%cpu=,args="], text=True)
    records = []
    for line in output.splitlines():
        fields = line.strip().split(maxsplit=3)
        if len(fields) != 4:
            continue
        pid, rss, cpu, command = fields
        if "llama-server" in command and "--model models/Qwen3-4B-Q4_K_M.gguf" in command:
            records.append({"pid": int(pid), "rss_bytes": int(rss) * 1024, "cpu_pct": float(cpu)})
    return records


def model_request(gateway: str, body: dict[str, Any]) -> dict[str, Any]:
    start = time.monotonic()
    response = call(f"{gateway}/function/llm/v1/chat/completions", {
        "model": "qwen3-4b", "max_tokens": 160, "temperature": 0, **body,
    })
    return {
        "elapsed_seconds": time.monotonic() - start,
        "message": response["choices"][0]["message"],
        "usage": response.get("usage"),
        "timings": response.get("timings"),
    }


def streaming(gateway: str) -> dict[str, Any]:
    body = {
        "model": "qwen3-4b", "stream": True, "temperature": 0, "max_tokens": 48,
        "messages": [{"role": "user", "content": "Write one sentence about an emperor penguin."}],
    }
    request = Request(
        f"{gateway}/function/llm/v1/chat/completions",
        data=json.dumps(body).encode(), headers={"Content-Type": "application/json"},
    )
    start = time.monotonic()
    first = None
    texts = []
    with urlopen(request, timeout=220) as response:
        for line in response:
            if not line.startswith(b"data: "):
                continue
            if line.strip() == b"data: [DONE]":
                break
            event = json.loads(line[6:])
            for choice in event.get("choices", []):
                if content := choice["delta"].get("content"):
                    first = first or time.monotonic() - start
                    texts.append(content)
    return {"first_text_seconds": first, "elapsed_seconds": time.monotonic() - start,
            "result": "".join(texts)}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gateway", required=True)
    parser.add_argument("--output", type=Path, default=Path(".local/qualification.json"))
    parser.add_argument("--native-resources", action="store_true")
    args = parser.parse_args()
    gateway = args.gateway.rstrip("/")
    report: dict[str, Any] = {"platform": platform.platform(), "architecture": platform.machine()}
    native_samples: list[list[dict[str, Any]]] = []
    done = threading.Event()

    def sampler() -> None:
        while not done.is_set():
            native_samples.append(process_snapshot())
            done.wait(0.75)

    thread = threading.Thread(target=sampler, daemon=True)
    if args.native_resources:
        thread.start()
    try:
        report["before"] = deployment(gateway, "llm")
        prompt = {"messages": [{"role": "user", "content": "What is 4 + 8? Give only the integer."}]}
        report["first"] = model_request(gateway, prompt)
        report["short_answer_valid"] = report["first"]["message"]["content"].strip() == "12"
        report["while_active"] = deployment(gateway, "llm")
        report["stream"] = streaming(gateway)
        schema = {
            "type": "object", "properties": {"answer": {"type": "integer"}},
            "required": ["answer"], "additionalProperties": False,
        }
        structured = {
            **prompt, "response_format": {
                "type": "json_schema", "json_schema": {"name": "calculation", "strict": True, "schema": schema},
            },
        }
        tool = {"type": "function", "function": {
            "name": "fetch_workshop_rule", "description": "Retrieve the named workshop rule",
            "parameters": {"type": "object", "properties": {"topic": {"type": "string"}},
                           "required": ["topic"], "additionalProperties": False},
        }}
        tool_prompt = {"messages": [
            {"role": "system", "content": "Use the supplied tool to retrieve current rules."},
            {"role": "user", "content": "Call fetch_workshop_rule to get the 'decimal precision' rule."},
        ], "tools": [tool]}
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            report["structured_concurrent"] = list(pool.map(lambda body: model_request(gateway, body),
                                                           [structured, structured]))
        report["tools"] = [model_request(gateway, tool_prompt) for _ in range(3)]
        report["structured_valid"] = sum(
            json.loads(item["message"]["content"]) == {"answer": 12}
            for item in report["structured_concurrent"]
        )
        report["tool_calls_valid"] = sum(
            any(call["function"]["name"] == "fetch_workshop_rule"
                and "topic" in json.loads(call["function"]["arguments"])
                for call in item["message"].get("tool_calls", []))
            for item in report["tools"]
        )
        start = time.monotonic()
        while time.monotonic() - start < 100:
            report["after"] = deployment(gateway, "llm")
            if report["after"]["NumberRequested"] == report["after"]["NumberReady"] == 0:
                break
            time.sleep(2)
        report["idle_observation_seconds"] = time.monotonic() - start
    except (HTTPError, URLError, TimeoutError, ValueError, KeyError) as error:
        report["error"] = str(error)
    finally:
        done.set()
        if args.native_resources:
            thread.join(timeout=3)
            report["native_samples"] = native_samples
            report["final_native_processes"] = process_snapshot()
        args.output.parent.mkdir(exist_ok=True, parents=True)
        args.output.write_text(json.dumps(report, indent=2) + "\n")

    assert "error" not in report, report.get("error")
    assert report["short_answer_valid"], "Plain chat did not follow the short-answer instruction"
    assert report["structured_valid"] == 2, "Structured outputs did not all satisfy the acceptance example"
    assert report["tool_calls_valid"] == 3, "Tool calls did not all satisfy the acceptance example"
    assert report["stream"]["first_text_seconds"] is not None, "No streamed text"
    assert report["after"]["NumberRequested"] == report["after"]["NumberReady"] == 0, (
        "Inference did not return to zero"
    )


if __name__ == "__main__":
    main()
