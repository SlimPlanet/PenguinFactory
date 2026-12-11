import json
from typing import Any

import httpx
from pydantic import SecretStr

ENDPOINT = "https://api.githubcopilot.com/mcp/"


class GitHubMCP:
    def __init__(self, http: httpx.AsyncClient, token: SecretStr, timeout: int):
        self.http = http
        self.token = token
        self.timeout = timeout

    async def call(self, name: str, arguments: dict[str, Any]) -> Any:
        headers = {
            "Authorization": f"Bearer {self.token.get_secret_value()}",
            "Accept": "application/json, text/event-stream",
            "X-MCP-Toolsets": "issues,pull_requests,repos",
        }
        hello = await self._post(headers, "initialize", {
            "protocolVersion": "2025-03-26", "capabilities": {},
            "clientInfo": {"name": "penguin-factory", "version": "0.1.0"},
        }, 1)
        headers["MCP-Protocol-Version"] = hello["protocolVersion"]
        await self._post(headers, "notifications/initialized", {})
        reply = await self._post(headers, "tools/call", {"name": name, "arguments": arguments}, 2)
        if reply.get("isError"):
            raise RuntimeError(f"GitHub MCP rejected {name}")
        for item in reply.get("content", []):
            if item.get("type") == "text":
                try:
                    return json.loads(item["text"])
                except ValueError:
                    if name in {"create_branch", "push_files"}:
                        return item["text"]
                    continue
        if "structuredContent" in reply:
            return reply["structuredContent"]
        raise RuntimeError(f"GitHub MCP returned no JSON for {name}")

    async def _post(
        self, headers: dict[str, str], method: str, params: dict[str, Any], identifier: int | None = None,
    ) -> Any:
        request: dict[str, Any] = {"jsonrpc": "2.0", "method": method, "params": params}
        if identifier is not None:
            request["id"] = identifier
        response = await self.http.post(ENDPOINT, headers=headers, json=request, timeout=self.timeout)
        response.raise_for_status()
        if session := response.headers.get("MCP-Session-Id"):
            headers["MCP-Session-Id"] = session
        if identifier is None:
            return None
        envelope: dict[str, Any] = {}
        if response.headers.get("Content-Type", "").startswith("text/event-stream"):
            for line in response.text.splitlines():
                if line.startswith("data:") and (message := json.loads(line[5:])).get("id") == identifier:
                    envelope = message
                    break
        else:
            envelope = response.json()
        if "result" not in envelope:
            raise RuntimeError(f"GitHub MCP rejected the {method} request")
        return envelope["result"]
