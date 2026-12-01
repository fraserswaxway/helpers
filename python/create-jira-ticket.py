import argparse
import json
import sys

import requests


class Jira:
    def __init__(self, base_url, token, email, debug=False):
        self.base = base_url.rstrip("/")
        self.api = "/rest/api/3"
        self.debug = debug
        self.s = requests.Session()
        self.s.auth = (email, token)
        self.s.headers.update({"Accept": "application/json", "Content-Type": "application/json"})

    def call(self, method, path, **kwargs):
        if self.debug:
            print(f"{method} {self.base}{path}")
            if "params" in kwargs:
                print("params: " + json.dumps(kwargs["params"], indent=2))
            if "json" in kwargs:
                print("data: " + json.dumps(kwargs["json"], indent=2))
        response = self.s.request(method, self.base + path, timeout=30, **kwargs)
        if not response.ok:
            try:
                detail = response.json()
            except ValueError:
                detail = response.text[:500]
            sys.exit(f"Jira {method} {path} failed: HTTP {response.status_code}\n{json.dumps(detail, indent=2)}")
        return response.json() if response.content else {}

    def find_user(self, query):
        users = self.call("GET", self.api + "/user/search", params={"query": query})
        if not users:
            sys.exit(f"No Jira user found for '{query}'")
        return {"accountId": users[0]["accountId"]}

    def field(self, name):
        for field in self.call("GET", self.api + "/field"):
            if field.get("name", "").casefold() == name.casefold():
                return field["id"]
        return None

    def create_issue(self, fields):
        return self.call("POST", self.api + "/issue", json={"fields": fields})


def main():
    parser = argparse.ArgumentParser(description="Create a Jira Cloud ticket")
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--debug", action="store_true", help="show requests without credentials")
    common.add_argument("--url", required=True, help="Jira Cloud site URL")
    common.add_argument("--token", required=True, help="Atlassian API token")
    common.add_argument("--email", required=True, help="Atlassian account email")
    common.add_argument("--project", required=True, help="project key")
    common.add_argument("--summary", required=True, help="issue summary")
    common.add_argument("--assignee", required=True, help="assignee email or search query")
    common.add_argument("--component", required=True, choices=["Fusion", "SmartEdge", "ST", "Sentinel"])
    common.add_argument("--dry-run", action="store_true", help="show create request without creating an issue")

    types = parser.add_subparsers(dest="type", required=True)
    epic = types.add_parser("Epic", parents=[common])
    story = types.add_parser("Story", parents=[common])
    task = types.add_parser("Sub-task", parents=[common])
    epic.add_argument("--name", required=True, help="Epic name (used if the field exists)")
    story.add_argument("--story-points", required=True, choices=["1", "2", "3", "5", "8", "13"])
    story.add_argument("--epic", required=True, help="parent Epic issue key")
    task.add_argument("--story", required=True, help="parent Story issue key")
    args = parser.parse_args()

    jira = Jira(args.url, args.token, args.email, args.debug)
    fields = {
        "project": {"key": args.project},
        "issuetype": {"name": args.type},
        "summary": args.summary,
        "assignee": jira.find_user(args.assignee),
        "components": [{"name": args.component}],
    }
    if args.type == "Epic":
        epic_name = jira.field("Epic Name")
        if epic_name:
            fields[epic_name] = args.name
        classification = jira.field("Epic Classification")
        if classification:
            fields[classification] = {"value": "Custom Project"}
    elif args.type == "Story":
        points = jira.field("Story Points")
        if not points:
            sys.exit("Jira field 'Story Points' not found")
        fields[points] = float(args.story_points)
        fields["parent"] = {"key": args.epic}
    else:
        fields["parent"] = {"key": args.story}

    if args.dry_run:
        print(f"POST {jira.base}{jira.api}/issue")
        print("data: " + json.dumps({"fields": fields}, indent=2))
        return

    created = jira.create_issue(fields)
    key = created["key"]
    print(f"Created {key} of type {args.type} see {jira.base}/browse/{key}")


if __name__ == "__main__":
    main()
