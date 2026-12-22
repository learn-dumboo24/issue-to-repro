"""The GitHub Actions entry point: a maintainer comments `/repro` on an issue to run the team, then
`/repro post` to post the result.

The workflow (`.github/workflows/repro.yml`) splits the work so no job holds both the model key and
a write token: the run job reads the issue from the event file, runs the team with the Claude key
and a read-only token, and stores `result.json`; the post job, with write access and no key, turns
that file into the comment. Nothing reaches the issue until a maintainer asks for it.
"""

import json
import subprocess
import time
from collections.abc import Callable
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from .backtest.runner import MAX_REPORT_CHARS, AgentRun, issue_prompt, run_cost
from .config import Settings
from .team import final_result

# Commenters GitHub reports as having a role on the repository; the workflow checks write access too.
MAINTAINER_ASSOCIATIONS = frozenset({"OWNER", "MEMBER", "COLLABORATOR"})
TOOL_URL = "https://github.com/learn-dumboo24/issue-to-repro"

Install = Callable[[Path], None]
RunPrompt = Callable[[str, Settings], AgentRun]


def parse_command(comment: str) -> str | None:
    """`run` for a first line of `/repro`, `post` for `/repro post`, otherwise None."""
    lines = [line.strip() for line in comment.strip().splitlines()]
    first = " ".join(lines[0].lower().split()) if lines else ""
    return {"/repro": "run", "/repro post": "post"}.get(first)


@dataclass(frozen=True)
class Request:
    repo: str
    issue: int
    title: str
    body: str
    command: str
    actor: str
    association: str

    @property
    def from_maintainer(self) -> bool:
        return self.association in MAINTAINER_ASSOCIATIONS


def request_from_event(event: dict[str, Any]) -> Request | None:
    """The request in an `issue_comment` event, or None if the comment is not a command on an
    issue (pull requests are left out: their code is not the repository's own)."""
    issue = event.get("issue") or {}
    comment = event.get("comment") or {}
    command = parse_command(comment.get("body") or "")
    if command is None or not issue or "pull_request" in issue:
        return None
    return Request(
        repo=event["repository"]["full_name"],
        issue=int(issue["number"]),
        title=issue.get("title") or "",
        body=issue.get("body") or "",
        command=command,
        actor=comment["user"]["login"],
        association=comment.get("author_association", "NONE"),
    )


@dataclass(frozen=True)
class ActionResult:
    repo: str
    issue: int
    commit: str
    verified: bool  # the sandbox reproduced it and the reviewer accepted the test
    verdict: str  # sandbox verdict of the last attempt, or no_attempt
    label: str | None  # triage label
    test_path: str | None
    test_code: str | None
    report: str  # the maintainer's Markdown (team.render_report)
    stopped: str | None
    models: str
    # Model cost of the run from the API's token counts; None if a model had no known price.
    # Seconds from the team's start to its report. Usage per agent (team.USAGE_KEYS).
    cost_usd: float | None = None
    seconds: float | None = None
    usage: dict[str, dict[str, float]] | None = None


def run_issue(
    request: Request,
    checkout: Path,
    settings: Settings,
    install: Install,
    run_prompt: RunPrompt,
    discussion: dict[str, Any] | None = None,
) -> ActionResult:
    """Install `checkout`'s environment and run the team on the request's issue."""
    if settings.sandbox != "docker":
        raise RuntimeError("an issue's tests run untrusted code: set SANDBOX=docker")
    install(checkout)
    commit = subprocess.run(
        ["git", "-C", str(checkout), "rev-parse", "HEAD"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()
    ref = f"{request.repo}#{request.issue}"
    started = time.monotonic()
    prompt = issue_prompt(ref, request.title, request.body, checkout, discussion)
    run = run_prompt(prompt, settings)
    result = final_result(run)
    return ActionResult(
        repo=request.repo,
        issue=request.issue,
        commit=commit,
        verified=result["verified"],
        verdict=result["verdict"],
        label=(run.triage or {}).get("label"),
        test_path=result.get("test_path"),
        test_code=result.get("test_code") or None,
        report=run.final_text[:MAX_REPORT_CHARS],
        stopped=run.stopped,
        models=settings.models,
        cost_usd=run_cost(run),
        seconds=round(time.monotonic() - started, 1),
        usage={a: {k: round(v, 6) for k, v in row.items()} for a, row in run.usage.items()},
    )


def write_result(result: ActionResult, out_dir: Path) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / "result.json"
    path.write_text(json.dumps(asdict(result), indent=1) + "\n", encoding="utf-8")
    return path


def summary(result: dict[str, Any]) -> str:
    """What the maintainer reads on the workflow run page before deciding to post."""
    state = "a verified failing test" if result["verified"] else "no verified test"
    return "\n".join(
        [
            f"## issue-to-repro on #{result['issue']}: {state}",
            "",
            comment_text(result),
            "",
            *spend_line(result),
            "---",
            (
                f"Comment `/repro post` on #{result['issue']} to post this on the issue. "
                "Nothing has been posted."
            ),
        ]
    )


def spend_line(result: dict[str, Any]) -> list[str]:
    """What the run cost the repository, for the run page only (never posted on the issue)."""
    cost, seconds = result.get("cost_usd"), result.get("seconds")
    if cost is None and seconds is None:
        return []
    parts = []
    if cost is not None:
        parts.append(f"model cost ${cost:.2f}")
    if seconds is not None:
        parts.append(f"{int(seconds // 60)} min {int(seconds % 60):02d} s")
    lines = [f"**This run:** {', '.join(parts)}.", ""]
    usage = result.get("usage") or {}
    if usage:
        lines += [
            "<details><summary>Usage per agent</summary>",
            "",
            "| Agent | Calls | Input | Cache write | Cache read | Output | Waiting on the API | Cost |",
            "|---|---|---|---|---|---|---|---|",
        ]
        for agent, row in usage.items():
            lines.append(
                f"| {agent} | {int(row['calls'])} | {int(row['input_tokens']):,} | "
                f"{int(row['cache_write_tokens']):,} | {int(row['cache_read_tokens']):,} | "
                f"{int(row['output_tokens']):,} | {row['seconds']:.0f} s | ${row['cost_usd']:.3f} |"
            )
        lines += ["", "</details>", ""]
    return lines


def comment_text(result: dict[str, Any]) -> str:
    report = (result.get("report") or "").strip()
    if report:
        return report
    reason = result.get("stopped") or "no report"
    return f"**NOT REPRODUCED:** the agents stopped before writing a report ({reason})."


def comment_body(result: dict[str, Any], approved_by: str) -> str:
    """The issue comment: the report, then who approved it and what wrote it."""
    commit = str(result.get("commit") or "")[:12]
    return "\n".join(
        [
            comment_text(result),
            "",
            "---",
            (
                f"<sub>Written by [issue-to-repro]({TOOL_URL}) on commit {commit}, with the test "
                f"run in an isolated sandbox. Posted at the request of @{approved_by}.</sub>"
            ),
        ]
    )


def load_result(path: Path, repo: str, issue: int) -> dict[str, Any]:
    """Read a stored result and check it belongs to this issue: a mix-up would post the wrong
    report."""
    result: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    if result.get("repo") != repo or result.get("issue") != issue:
        raise ValueError(
            f"result is for {result.get('repo')}#{result.get('issue')}, not {repo}#{issue}"
        )
    return result
