"""Create a dedicated GitHub Project and configure its workshop Status options."""
import argparse
import json
import subprocess

STATES = {
    "Backlog": "GRAY", "Specification": "BLUE", "To Review": "PURPLE",
    "Ready": "GREEN", "Queued": "BLUE", "Coding": "YELLOW", "Testing": "YELLOW",
    "Review": "PURPLE", "Done": "GREEN", "Blocked": "ORANGE", "Failed": "RED",
}


def graph(query: str, **variables: object) -> dict[str, object]:
    result = subprocess.run(
        ["gh", "api", "graphql", "--input", "-"],
        input=json.dumps({"query": query, "variables": variables}),
        text=True,
        check=True,
        stdout=subprocess.PIPE,
    )
    reply = json.loads(result.stdout)
    if "errors" in reply:
        raise RuntimeError([error["message"] for error in reply["errors"]])
    return reply["data"]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--owner", required=True, help="Account or organization that owns the board")
    parser.add_argument("--repository", required=True, help="Full owner/repository identifier")
    parser.add_argument("--title", default="Penguin Calculator Workshop")
    parser.add_argument("--organization", action="store_true")
    args = parser.parse_args()
    resource = "organization" if args.organization else "user"
    options = "field(name:\"Status\") { ... on ProjectV2SingleSelectField { id options { name } } }"
    query = (
        "query ($owner:String!,$cursor:String) { "
        f"{resource}(login:$owner) {{ id projectsV2(first:50, after:$cursor) {{ "
        f"nodes {{ id title url {options} }} pageInfo {{ endCursor hasNextPage }} }} }} }}"
    )
    project = None
    cursor = None
    while True:
        root = graph(query, owner=args.owner, cursor=cursor)[resource]
        projects = root["projectsV2"]
        project = next((node for node in projects["nodes"] if node["title"] == args.title), None)
        if project or not projects["pageInfo"]["hasNextPage"]:
            break
        cursor = projects["pageInfo"]["endCursor"]

    if project is None:
        project = graph(
            "mutation($owner:ID!,$title:String!) { createProjectV2(input:{ownerId:$owner,title:$title}) "
            f"{{ projectV2 {{ id title url {options} }} }} }}",
            owner=root["id"], title=args.title,
        )["createProjectV2"]["projectV2"]
        graph(
            """mutation($input:UpdateProjectV2FieldInput!) {
                updateProjectV2Field(input:$input) { projectV2Field {
                  ... on ProjectV2SingleSelectField { id options { name } }
                } }
            }""",
            input={"fieldId": project["field"]["id"], "singleSelectOptions": [
                {"name": name, "color": color, "description": name} for name, color in STATES.items()
            ]},
        )
    else:
        existing = {option["name"] for option in project["field"]["options"]}
        if missing := set(STATES).difference(existing):
            raise SystemExit(
                "The existing board needs these options. Add them in GitHub Settings to preserve "
                f"current cards and assignments: {', '.join(sorted(missing))}"
            )

    repository = subprocess.check_output(
        ["gh", "api", f"repos/{args.repository}", "--jq", ".node_id"], text=True
    ).strip()
    graph(
        """mutation($input:LinkProjectV2ToRepositoryInput!) {
            linkProjectV2ToRepository(input:$input) { repository { nameWithOwner } }
        }""",
        input={"projectId": project["id"], "repositoryId": repository},
    )
    print(project["url"])
    print(f"PENGUIN__GITHUB__PROJECT_ID={project['id']}")
    print("In GitHub Projects, select the Board layout and group by Status.")


if __name__ == "__main__":
    main()
