"""A trial on a repository's own fixed issues: what the tool would have done for its maintainers.

A maintainer is more likely to keep a tool after seeing it work on their own code. The trial picks
the newest issues the repository has fixed, runs the team on each at the commit before the fix,
and checks each claimed test against the maintainers' real fix, exactly as the backtests do.
Nothing is posted anywhere.

It runs in two steps so that nobody pays without agreeing first:
1. `plan` mines the fixed issues and states what a run would cost. It makes no model calls.
2. `run` needs a spending limit and stops before any issue that might take the spend past it.
"""

import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from .backtest.dataset import Case, read_jsonl, write_jsonl
from .backtest.pricing import worst_case_cost
from .config import Settings

# Median cost of one issue with the shipped team (Opus 5.6 reproducer and reviewer, Sonnet 5.6
# triager and reporter), estimated from JavaScript run 11's recorded steps (on Opus 5.6).
MEDIAN_USD_PER_ISSUE = 0.57
PLAN_FILE = "plan.json"
CASES_FILE = "cases.jsonl"
RESULTS_FILE = "results.jsonl"


@dataclass(frozen=True)
class Plan:
    repo: str
    issues: list[int]
    expected_usd: float  # at the median cost per issue
    worst_case_per_issue_usd: float  # the per-issue token cap at the priciest model's rates
    limit_for_all_usd: float  # a spending limit that lets every issue run

    @property
    def count(self) -> int:
        return len(self.issues)


def make_plan(repo: str, cases: list[Case], settings: Settings) -> Plan:
    worst = worst_case_cost(settings)
    expected = round(len(cases) * MEDIAN_USD_PER_ISSUE, 2)
    # The run stops before an issue when spent + worst case would pass the limit, so the limit
    # that lets the last issue start is the expected spend before it plus one worst case.
    needed = round(max(0, len(cases) - 1) * MEDIAN_USD_PER_ISSUE + worst, 2) if cases else 0.0
    return Plan(
        repo=repo,
        issues=[c.issue_number for c in cases],
        expected_usd=expected,
        worst_case_per_issue_usd=round(worst, 2),
        limit_for_all_usd=max(needed, expected),
    )


def write_plan(plan: Plan, cases: list[Case], folder: Path) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    (folder / PLAN_FILE).write_text(json.dumps(asdict(plan), indent=1), encoding="utf-8")
    write_jsonl(cases, folder / CASES_FILE)


def read_plan(folder: Path) -> tuple[Plan, list[Case]]:
    data = json.loads((folder / PLAN_FILE).read_text(encoding="utf-8"))
    return Plan(**data), read_jsonl(folder / CASES_FILE)


def plan_markdown(plan: Plan) -> str:
    if not plan.count:
        return (
            f"# Trial plan for {plan.repo}\n\nNo fixed issues were found: the trial needs commits "
            'or merged pull requests that close an issue ("Fixes #123").\n'
        )
    issues = ", ".join(f"#{n}" for n in plan.issues)
    return (
        f"# Trial plan for {plan.repo}\n\n"
        f"The trial would run the agent team on your {plan.count} newest fixed issues ({issues}), "
        "each at the commit before your fix, and check every test it writes against your real "
        "fix. Nothing is posted.\n\n"
        f"- **Expected cost:** about ${plan.expected_usd:.2f} on your Anthropic API key "
        f"(${MEDIAN_USD_PER_ISSUE:.2f} an issue at the median).\n"
        f"- **At most:** the run stops before any issue that could take the spend past your "
        f"limit. One issue can cost up to ${plan.worst_case_per_issue_usd:.2f}.\n\n"
        f"**Nothing has been spent.** To run it, start the workflow again with `max_usd` set to "
        f"your limit. ${plan.limit_for_all_usd:.2f} lets every issue run; a lower limit runs "
        "fewer.\n"
    )


def run_trial(
    folder: Path,
    source: str,
    max_usd: float | None,
    settings: Settings,
    prepare: Any = None,
    run_agents: Any = None,
    log: Any = print,
) -> list[Any]:
    """Run the planned issues under a spending limit. Refuses without one, or outside the
    docker sandbox: the issues are public text, and the agents' tests run code shaped by it."""
    from .backtest.runner import default_prepare, run_backtest

    if max_usd is None or max_usd <= 0:
        raise ValueError("a trial run spends money: give a spending limit (max_usd)")
    if settings.sandbox != "docker":
        raise RuntimeError("a trial runs tests shaped by issue text: set SANDBOX=docker")
    _, cases = read_plan(folder)
    capped = settings.model_copy(update={"backtest_max_usd": max_usd})
    prepare = prepare or default_prepare(source, settings.workspace_root)
    return run_backtest(cases, folder / RESULTS_FILE, prepare, run_agents, capped, log=log)


def trial_markdown(plan: Plan, results: list[dict[str, Any]]) -> str:
    """What the maintainer gets: per issue, whether a test was written and whether their own fix
    makes it pass, then the cost."""
    from .backtest.report import render_markdown

    verified = sum(1 for r in results if r.get("fail_to_pass"))
    claimed = sum(1 for r in results if r.get("verdict") == "reproduced")
    spent = sum(r.get("cost_usd") or 0.0 for r in results)
    skipped = plan.count - len(results)
    head = [
        f"# Trial on {plan.repo}",
        "",
        (
            f"**{verified} of {len(results)} issues got a test that fails before your fix and "
            f"passes with it.** The team claimed {claimed}; a claim your fix does not confirm is "
            "a miss."
        ),
        "",
        f"Spent about ${spent:.2f} (an upper-bound estimate from token counts).",
    ]
    if skipped > 0:
        head += ["", f"{skipped} planned issues did not run: the spending limit was reached."]
    report = render_markdown(results, "Per issue") if results else ""
    return "\n".join(head) + "\n\n" + report
