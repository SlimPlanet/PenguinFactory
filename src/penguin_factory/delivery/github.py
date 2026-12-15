import asyncio
import hashlib
from collections.abc import Callable
from typing import Any
from urllib.parse import urlsplit
from uuid import UUID

import httpx
from pydantic import BaseModel, Field

from ..settings import GitHubSettings
from .domain import Check, Specification, State
from .github_mcp import GitHubMCP


class IssueRepository(BaseModel):
    name_with_owner: str = Field(alias="nameWithOwner")


class Issue(BaseModel):
    id: str
    number: int
    title: str
    body: str
    url: str
    repository: IssueRepository

    @property
    def brief(self) -> str:
        return self.body.split("<!-- penguin-spec:", 1)[0].strip()


class ProjectCard(BaseModel):
    id: str
    content: Issue
    status: State | None


class ProjectField(BaseModel):
    id: str
    options: list[dict[str, str]]

    def option(self, state: State) -> str:
        return next(option["id"] for option in self.options if option["name"] == state)


class Pull(BaseModel):
    number: int
    html_url: str
    head: dict[str, Any]
    merged_at: str | None = None


class GitHub:
    def __init__(self, http: httpx.AsyncClient, settings: GitHubSettings):
        self.http = http
        self.settings = settings
        self.mcp = (GitHubMCP(http, settings.token, settings.request_timeout)
                    if settings.mcp_enabled and settings.token is not None else None)

    def _repository_arguments(self) -> dict[str, str]:
        owner, repository = self.settings.repository.split("/", 1)
        return {"owner": owner, "repo": repository}

    def _mcp_resource_number(self, result: dict[str, Any], kind: str) -> int:
        url = result.get("url")
        if not isinstance(url, str):
            raise RuntimeError(f"GitHub MCP returned no {kind} URL")
        path = urlsplit(url).path.rstrip("/")
        prefix = f"/{self.settings.repository}/{kind}/"
        if not path.startswith(prefix) or not path[len(prefix):].isdigit():
            raise RuntimeError(f"GitHub MCP returned an unexpected {kind} URL")
        return int(path[len(prefix):])

    @property
    def configured(self) -> bool:
        return self.settings.project_id is not None and self.settings.token is not None

    @property
    def repo(self) -> str:
        return f"/repos/{self.settings.repository}"

    @property
    def project_id(self) -> str:
        if self.settings.project_id is None:
            raise ValueError("Configure a workshop GitHub Project first")
        return self.settings.project_id

    def feature_branch(self, issue_number: int) -> str:
        return f"penguin/{self.settings.campaign}/issue-{issue_number}"

    async def branch_exists(self, branch: str) -> bool:
        return await self.branch_head(branch) is not None

    async def branch_head(self, branch: str) -> str | None:
        try:
            data = await self.request("GET", f"{self.repo}/git/ref/heads/{branch}")
        except httpx.HTTPStatusError as error:
            if error.response.status_code != 404:
                raise
            return None
        return str(data["object"]["sha"])

    async def publish_sources(self, branch: str, base: str, files: dict[str, str], message: str) -> str:
        if not files:
            raise RuntimeError("Verified files are required")
        head = await self.branch_head(branch)
        if head is None:
            if await self.branch_head(self.settings.default_branch) != base:
                raise RuntimeError("The repository base moved after code verification")
            if self.mcp:
                await self.mcp.call("create_branch", {
                    **self._repository_arguments(), "branch": branch,
                    "from_branch": self.settings.default_branch,
                })
            else:
                await self.request("POST", f"{self.repo}/git/refs",
                                   json={"ref": f"refs/heads/{branch}", "sha": base})
            head = await self.branch_head(branch)
        if head == base:
            if self.mcp:
                await self.mcp.call("push_files", {
                    **self._repository_arguments(), "branch": branch, "message": message,
                    "files": [{"path": path, "content": content} for path, content in files.items()],
                })
            else:
                original = await self.request("GET", f"{self.repo}/git/commits/{base}")
                tree = await self.request("POST", f"{self.repo}/git/trees", json={
                    "base_tree": original["tree"]["sha"],
                    "tree": [{"path": path, "mode": "100644", "type": "blob", "content": content}
                             for path, content in files.items()],
                })
                revision = await self.request("POST", f"{self.repo}/git/commits", json={
                    "message": message, "tree": tree["sha"], "parents": [base],
                })
                await self.request("PATCH", f"{self.repo}/git/refs/heads/{branch}",
                                   json={"sha": revision["sha"], "force": False})
            head = await self.branch_head(branch)
        if head is None or head == base:
            raise RuntimeError("GitHub did not return the feature commit")
        commit = await self.request("GET", f"{self.repo}/commits/{head}")
        parents = [parent["sha"] for parent in commit["parents"]]
        actual = {file["filename"]: file["sha"] for file in commit["files"] if file["status"] != "removed"}
        expected: dict[str, str] = {}
        for path, content in files.items():
            encoded = content.encode()
            expected[path] = hashlib.sha1(f"blob {len(encoded)}\0".encode() + encoded,
                                         usedforsecurity=False).hexdigest()
        if parents != [base] or len(commit["files"]) != len(expected) or actual != expected:
            raise RuntimeError("The remote commit does not match the verified sources")
        return head

    async def request(self, method: str, path: str, **kwargs: Any) -> Any:
        if self.settings.token is None:
            raise ValueError("Configure a GitHub integration credential first")
        response = await self.http.request(
            method,
            self.settings.api_url.rstrip("/") + path,
            headers={
                "Authorization": f"Bearer {self.settings.token.get_secret_value()}",
                "Accept": "application/vnd.github+json",
            },
            timeout=self.settings.request_timeout,
            **kwargs,
        )
        response.raise_for_status()
        return response.json()

    async def graphql(self, query: str, variables: dict[str, Any]) -> dict[str, Any]:
        response = await self.request("POST", "/graphql", json={"query": query, "variables": variables})
        if response.get("errors"):
            raise RuntimeError("GitHub rejected the Projects GraphQL operation")
        return dict(response["data"])

    async def board(self) -> tuple[ProjectField, list[ProjectCard]]:
        cards: list[ProjectCard] = []
        cursor: str | None = None
        while True:
            data = await self.graphql(
                """query($id:ID!,$cursor:String) {
                  node(id:$id) { ... on ProjectV2 {
                    field(name:"Status") {
                      ... on ProjectV2SingleSelectField { id options { id name } }
                    }
                    items(first: 50, after: $cursor) {
                      pageInfo { endCursor hasNextPage }
                      nodes {
                        id
                        fieldValueByName(name:"Status") {
                          ... on ProjectV2ItemFieldSingleSelectValue { name }
                        }
                        content {
                          ... on Issue { id number title body url repository { nameWithOwner } }
                        }
                      }
                    }
                  } }
                }""", {"id": self.project_id, "cursor": cursor},
            )
            root = data["node"]
            field = ProjectField.model_validate(root["field"])
            items = root["items"]
            for node in items["nodes"]:
                content: dict[str, Any] = node.get("content") or {}
                repository: dict[str, Any] = content.get("repository") or {}
                owner = repository.get("nameWithOwner")
                if owner != self.settings.repository:
                    continue
                issue = Issue.model_validate(content)
                current_field: dict[str, Any] = node.get("fieldValueByName") or {}
                name: Any = current_field.get("name")
                if name is None or name in State:
                    cards.append(ProjectCard(id=node["id"], content=issue, status=name))
            if not items["pageInfo"]["hasNextPage"]:
                return field, cards
            cursor = items["pageInfo"]["endCursor"]

    async def move(self, field: ProjectField, item_id: str, state: State) -> None:
        await self.graphql(
            """mutation($input:UpdateProjectV2ItemFieldValueInput!) {
                updateProjectV2ItemFieldValue(input:$input) { projectV2Item { id } }
            }""",
            {"input": {"projectId": self.project_id, "itemId": item_id, "fieldId": field.id,
                       "value": {"singleSelectOptionId": field.option(state)}}},
        )

    async def attach(self, issue_id: str) -> str:
        data = await self.graphql(
            """mutation($input:AddProjectV2ItemByIdInput!) {
                 addProjectV2ItemById(input:$input) { item { id } }
            }""",
            {"input": {"projectId": self.project_id, "contentId": issue_id}},
        )
        return str(data["addProjectV2ItemById"]["item"]["id"])

    async def issue(self, number: int) -> dict[str, Any]:
        return dict(await self.request("GET", f"{self.repo}/issues/{number}"))

    async def issue_by_marker(self, key: UUID) -> dict[str, Any] | None:
        marker = f"<!-- penguin-request:{key} -->"
        for page in range(1, 21):
            items = await self.request(
                "GET", f"{self.repo}/issues", params={"state": "all", "per_page": 100, "page": page}
            )
            for issue in items:
                if "pull_request" not in issue and marker in (issue.get("body") or ""):
                    return dict(issue)
            if len(items) < 100:
                return None
        raise RuntimeError("Issue reconciliation exceeded the workshop repository budget")

    async def create_issue(self, title: str, body: str, key: UUID) -> dict[str, Any]:
        marked = f"{body}\n\n<!-- penguin-request:{key} -->"
        if self.mcp is not None:
            result = await self.mcp.call("issue_write", {
                **self._repository_arguments(), "method": "create", "title": title, "body": marked,
            })
            return await self.issue(self._mcp_resource_number(result, "issues"))
        return dict(await self.request(
            "POST", f"{self.repo}/issues",
            json={"title": title, "body": marked},
        ))

    async def specification_matches(self, issue: Issue, specification: Specification) -> bool:
        body = specification.issue_body(issue.brief).strip()
        return (issue.body.strip() == body
                or await self._has_comment(issue.number, lambda text: text.strip() == body))

    async def _has_comment(self, issue_number: int, matches: Callable[[str], bool]) -> bool:
        for page in range(1, 21):
            if self.mcp is not None:
                comments = await self.mcp.call("issue_read", {
                    **self._repository_arguments(), "method": "get_comments", "issue_number": issue_number,
                    "perPage": 100, "page": page,
                })
            else:
                comments = await self.request(
                    "GET", f"{self.repo}/issues/{issue_number}/comments",
                    params={"per_page": 100, "page": page},
                )
            if any(matches(comment.get("body") or "") for comment in comments):
                return True
            if len(comments) < 100:
                return False
        raise RuntimeError("Comment reconciliation exceeded the workshop repository budget")

    async def add_comment(self, issue_number: int, body: str) -> None:
        if self.mcp is not None:
            await self.mcp.call("add_issue_comment", {
                **self._repository_arguments(), "issue_number": issue_number, "body": body,
            })
        else:
            await self.request("POST", f"{self.repo}/issues/{issue_number}/comments", json={"body": body})

    async def notify_activity(self, event: dict[str, Any]) -> None:
        if not self.configured:
            raise RuntimeError("GitHub is unavailable for the activity notification")
        marker = f"<!-- penguin-activity:{event['notification_id']} -->"
        issue_number: int = event["issue_number"]
        if await self._has_comment(issue_number, lambda text: marker in text):
            return
        previous, state = event["previous_state"], event["state"]
        heading = f"{previous} → {state}" if previous and previous != state else state
        await self.add_comment(issue_number, f"**{heading}**\n\n{event['message']}\n\n{marker}")

    async def publish_specification(self, issue: Issue, specification: Specification) -> None:
        if await self.specification_matches(issue, specification):
            return
        body = specification.issue_body(issue.brief).strip()
        if self.mcp is not None:
            await self.add_comment(issue.number, body)
            return
        path = f"{self.repo}/issues/{issue.number}"
        try:
            await self.request("PATCH", path, json={"body": body})
        except httpx.HTTPStatusError as error:
            if error.response.status_code not in {403, 405}:
                raise
            await self.add_comment(issue.number, body)

    async def pull_for_branch(self, branch: str) -> Pull | None:
        owner = self.settings.repository.split("/")[0]
        results = await self.request(
            "GET", f"{self.repo}/pulls", params={"head": f"{owner}:{branch}", "state": "all"}
        )
        return Pull.model_validate(results[0]) if results else None

    async def pull(self, number: int) -> Pull:
        return Pull.model_validate(await self.request("GET", f"{self.repo}/pulls/{number}"))

    async def same_commit_content(self, previous: str, current: str) -> bool:
        before, after = await asyncio.gather(
            self.request("GET", f"{self.repo}/commits/{previous}"),
            self.request("GET", f"{self.repo}/commits/{current}"),
        )
        return (before["commit"]["tree"]["sha"] == after["commit"]["tree"]["sha"]
                and [item["sha"] for item in before["parents"]] == [item["sha"] for item in after["parents"]])

    async def open_pull(self, title: str, branch: str, issue: int) -> Pull:
        body = f"Closes #{issue}.\n\nReview the acceptance evidence before merging."
        if self.mcp is not None:
            result = await self.mcp.call("create_pull_request", {
                **self._repository_arguments(), "title": title, "head": branch,
                "base": self.settings.default_branch, "body": body,
            })
            return await self.pull(self._mcp_resource_number(result, "pull"))
        return Pull.model_validate(await self.request(
            "POST", f"{self.repo}/pulls",
            json={"title": title, "head": branch, "base": self.settings.default_branch,
                  "body": body},
        ))

    async def checks(self, sha: str) -> list[Check]:
        data = await self.request("GET", f"{self.repo}/commits/{sha}/check-runs",
                                  params={"filter": "latest", "per_page": 100})
        return [Check.model_validate(check) for check in data["check_runs"]]
