#!/usr/bin/env python3
"""Create or update the single tracking issue for the monthly link audit.

The issue is found by its label (`link-audit`), never by title, so there is
never more than one. If there are no actionable problems the issue is updated
and closed; if problems come back it is reopened. Nothing is ever deleted from
the README.

Environment: GITHUB_TOKEN, GITHUB_REPOSITORY, optional GITHUB_RUN_ID/GITHUB_SERVER_URL.
"""
from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request

LABEL = "link-audit"
TITLE = "Monthly link audit: entries that need a maintainer review"
API = "https://api.github.com"
MAX_BODY = 60000


def call(method: str, path: str, token: str, payload: dict | None = None):
    req = urllib.request.Request(
        API + path,
        method=method,
        data=json.dumps(payload).encode() if payload is not None else None,
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "Content-Type": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            raw = r.read()
            return json.loads(raw) if raw else None
    except urllib.error.HTTPError as exc:
        print(f"GitHub API {method} {path} failed: {exc.code} {exc.read().decode()[:300]}", file=sys.stderr)
        raise


def main() -> int:
    md_path, json_path = sys.argv[1], sys.argv[2]
    token = os.environ["GITHUB_TOKEN"]
    repo = os.environ["GITHUB_REPOSITORY"]
    results = json.load(open(json_path, encoding="utf-8"))
    report = open(md_path, encoding="utf-8").read()
    actionable = [r for r in results if r["severity"] in ("warn", "broken")]

    run_url = ""
    if os.environ.get("GITHUB_RUN_ID"):
        run_url = f"\n\n[Workflow run]({os.environ.get('GITHUB_SERVER_URL', 'https://github.com')}/{repo}/actions/runs/{os.environ['GITHUB_RUN_ID']}) · the full JSON is attached to the run as the `link-audit` artifact."
    footer = (
        "\n\n---\nThis issue is maintained by the monthly link audit workflow. It is updated in place; it never deletes entries. "
        "A maintainer decides what to fix, move to *Temporarily unavailable* or remove." + run_url
    )
    body = report
    if len(body) + len(footer) > MAX_BODY:
        body = body[: MAX_BODY - len(footer) - 200] + "\n\n_Report truncated. See the workflow artifact for the complete list._"
    body += footer

    # make sure the label exists
    try:
        call("POST", f"/repos/{repo}/labels", token, {"name": LABEL, "color": "d4c5f9", "description": "Automated monthly link audit"})
    except urllib.error.HTTPError as exc:
        if exc.code != 422:  # already exists
            raise

    existing = call("GET", f"/repos/{repo}/issues?labels={LABEL}&state=all&per_page=5&sort=created&direction=asc", token)
    existing = [i for i in existing if "pull_request" not in i]
    if existing:
        number = existing[0]["number"]
        state = "open" if actionable else "closed"
        call("PATCH", f"/repos/{repo}/issues/{number}", token, {"title": TITLE, "body": body, "state": state})
        print(f"Updated issue #{number} ({state}), {len(actionable)} actionable entries.")
    elif actionable:
        issue = call("POST", f"/repos/{repo}/issues", token, {"title": TITLE, "body": body, "labels": [LABEL]})
        print(f"Created issue #{issue['number']}, {len(actionable)} actionable entries.")
    else:
        print("No actionable problems and no existing issue: nothing to do.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
