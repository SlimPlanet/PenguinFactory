from typing import Any
from uuid import UUID

import httpx
from pydantic import BaseModel, Field

from ..settings import GitHubSettings
from .domain import Check, Specification, State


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
        return dict(await self.request(
            "POST", f"{self.repo}/issues",
            json={"title": title, "body": f"{body}\n\n<!-- penguin-request:{key} -->"},
        ))

    async def specification_matches(self, issue: Issue, specification: Specification) -> bool:
        body = specification.issue_body(issue.brief).strip()
        if issue.body.strip() == body:
            return True
        for page in range(1, 21):
            comments = await self.request(
                "GET", f"{self.repo}/issues/{issue.number}/comments", params={"per_page": 100, "page": page},
            )
            if any((comment.get("body") or "").strip() == body for comment in comments):
                return True
            if len(comments) < 100:
                return False
        raise RuntimeError("Comment reconciliation exceeded the workshop repository budget")

    async def publish_specification(self, issue: Issue, specification: Specification) -> None:
        if await self.specification_matches(issue, specification):
            return
        body = specification.issue_body(issue.brief).strip()
        path = f"{self.repo}/issues/{issue.number}"
        try:
            await self.request("PATCH", path, json={"body": body})
        except httpx.HTTPStatusError as error:
            if error.response.status_code not in {403, 405}:
                raise
            await self.request("POST", f"{path}/comments", json={"body": body})

    async def pull_for_branch(self, branch: str) -> Pull | None:
        owner = self.settings.repository.split("/")[0]
        results = await self.request(
            "GET", f"{self.repo}/pulls", params={"head": f"{owner}:{branch}", "state": "all"}
        )
        return Pull.model_validate(results[0]) if results else None

    async def pull(self, number: int) -> Pull:
        return Pull.model_validate(await self.request("GET", f"{self.repo}/pulls/{number}"))

    async def open_pull(self, title: str, branch: str, issue: int) -> Pull:
        return Pull.model_validate(await self.request(
            "POST", f"{self.repo}/pulls",
            json={"title": title, "head": branch, "base": self.settings.default_branch,
                  "body": f"Closes #{issue}.\n\nReview the acceptance evidence before merging."},
        ))

    async def checks(self, sha: str) -> list[Check]:
        data = await self.request("GET", f"{self.repo}/commits/{sha}/check-runs",
                                  params={"filter": "latest", "per_page": 100})
        return [Check.model_validate(check) for check in data["check_runs"]]
