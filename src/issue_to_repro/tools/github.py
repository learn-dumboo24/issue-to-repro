"""Read public GitHub issues through the REST API."""

import json
import re
import sys
import urllib.request
from collections.abc import Callable
from typing import Any

from ..config import get_settings

REPO_PATTERN = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
MAX_BODY_CHARS = 20_000


def fetch_issue(repo: str, number: int) -> dict[str, Any]:
    """Return the issue's title, body, labels and state. `repo` is "owner/name"."""
    if not REPO_PATTERN.match(repo):
        raise ValueError(f"repo must look like 'owner/name', got {repo!r}")
    if number < 1:
        raise ValueError("issue number must be positive")
    data = _get_json(f"https://api.github.com/repos/{repo}/issues/{number}")
    if not isinstance(data, dict):
        raise TypeError(f"unexpected response for {repo}#{number}")
    return parse_issue(data)


def list_open_issues(repo: str, per_page: int = 100) -> list[dict[str, Any]]:
    """The newest open issues of `repo` (pull requests left out), each as `parse_issue` returns
    it plus its number and comment count."""
    if not REPO_PATTERN.match(repo):
        raise ValueError(f"repo must look like 'owner/name', got {repo!r}")
    if not 1 <= per_page <= 100:
        raise ValueError("per_page must be between 1 and 100")
    url = (
        f"https://api.github.com/repos/{repo}/issues"
        f"?state=open&sort=created&direction=desc&per_page={per_page}"
    )
    data = _get_json(url)
    if not isinstance(data, list):
        raise TypeError(f"unexpected response listing issues of {repo}")
    issues = []
    for item in data:
        if "pull_request" in item:
            continue
        issue = parse_issue(item)
        issue["number"] = item["number"]
        issue["comments"] = item.get("comments", 0)
        issues.append(issue)
    return issues


# How much of an issue's discussion the agents see (live runs only; backtests hide it).
MAX_COMMENTS = 30  # the newest ones
MAX_COMMENT_CHARS = 2_000
MAX_PULL_FILES = 30


def fetch_discussion(
    repo: str, number: int, get: Callable[[str], Any] | None = None
) -> dict[str, Any]:
    """The issue's comments (newest MAX_COMMENTS, oldest first) and the pull requests that link to
    it, each with its state and, in the same repository, the files it changes.

    For live runs only: in a backtest the discussion would give the fix away."""
    if not REPO_PATTERN.match(repo):
        raise ValueError(f"repo must look like 'owner/name', got {repo!r}")
    get = get or _get_json
    api = f"https://api.github.com/repos/{repo}"
    comments = []
    for item in (get(f"{api}/issues/{number}/comments?per_page=100") or [])[-MAX_COMMENTS:]:
        body = item.get("body") or ""
        comments.append(
            {
                "author": (item.get("user") or {}).get("login", ""),
                "role": item.get("author_association", "NONE"),
                "at": item.get("created_at", ""),
                "body": body[:MAX_COMMENT_CHARS],
                "truncated": len(body) > MAX_COMMENT_CHARS,
            }
        )
    pulls: list[dict[str, Any]] = []
    for event in get(f"{api}/issues/{number}/timeline?per_page=100") or []:
        source = (event.get("source") or {}).get("issue") or {}
        if event.get("event") != "cross-referenced" or "pull_request" not in source:
            continue
        source_repo = (source.get("repository") or {}).get("full_name") or repo
        merged = bool((source.get("pull_request") or {}).get("merged_at"))
        pull = {
            "repo": source_repo,
            "number": source["number"],
            "title": source.get("title", ""),
            "state": "merged" if merged else source.get("state", ""),
            "url": source.get("html_url", ""),
            "files": [],
        }
        if any(p["repo"] == pull["repo"] and p["number"] == pull["number"] for p in pulls):
            continue
        if source_repo == repo:
            files = get(f"{api}/pulls/{source['number']}/files?per_page=100") or []
            pull["files"] = [f["filename"] for f in files[:MAX_PULL_FILES]]
        pulls.append(pull)
    return {"comments": comments, "pulls": pulls}


def discussion_or_none(
    repo: str, number: int, fetch: Callable[..., dict[str, Any]] = fetch_discussion
) -> dict[str, Any] | None:
    """fetch_discussion, or None if GitHub could not be read: the team then works from the issue
    alone."""
    try:
        return fetch(repo, number)
    except (OSError, ValueError, TypeError, KeyError) as exc:
        print(f"could not read the discussion of {repo}#{number}: {exc}", file=sys.stderr)
        return None


def _get_json(url: str) -> Any:
    request = urllib.request.Request(
        url, headers={"Accept": "application/vnd.github+json", "User-Agent": "issue-to-repro"}
    )
    token = get_settings().github_token
    if token:
        request.add_header("Authorization", f"Bearer {token.get_secret_value()}")
    with urllib.request.urlopen(request, timeout=20) as response:  # raises on HTTP errors
        return json.load(response)


def parse_issue(data: dict[str, Any]) -> dict[str, Any]:
    body = data.get("body") or ""
    return {
        "url": data["html_url"],
        "title": data["title"],
        "body": body[:MAX_BODY_CHARS],
        "body_truncated": len(body) > MAX_BODY_CHARS,
        "labels": [label["name"] for label in data.get("labels", [])],
        "state": data["state"],
        "created_at": data.get("created_at", ""),
        "is_pull_request": "pull_request" in data,
    }
