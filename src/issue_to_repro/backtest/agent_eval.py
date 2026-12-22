"""Evaluate the agent team's prompts with agents that run outside this process.

The team's roles (agents.py) can be played by any Claude agent that can run shell commands, such
as a Claude Code subagent. Everything that decides a result stays in this code:

1. `prepare` builds each case's checkout at the buggy commit and writes a case directory with the
   task. The checkout's git metadata is moved aside, so the fix is not in reach of the agents.
2. The agents use the pipeline's own tools through `issue-to-repro tool`, which logs every call
   in the case directory. A run_reproduction verdict comes from the sandbox, never from an agent.
3. The agents write their structured hand-offs (triage.json, give_up.json, review-N.json) with
   the same fields as the team's report_triage, give_up and submit_review tools.
4. `score` restores the git metadata and scores each case exactly as a backtest does: the last
   sandbox-verified test must also pass once the maintainers' fix is applied.
"""

import json
import shutil
import subprocess
from pathlib import Path
from typing import Any

from .. import agents, report
from ..config import Settings, get_settings
from ..tools import call_tool
from .checkout import prepare_checkout, setup_error_text
from .dataset import Case
from .node_env import UnsupportedProject
from .runner import AgentRun, CaseResult, issue_prompt, run_backtest

HIDDEN_GIT = ".git.eval-hidden"
TOOL_LOG = "tools.jsonl"
REPRO_LOG = "repro.jsonl"


def case_slug(case: Case) -> str:
    return f"{case.repo.replace('/', '__')}-{case.issue_number}"


def prepare(
    cases: list[Case], source: str | Path, eval_dir: str | Path, workspace_root: str | Path
) -> list[dict[str, Any]]:
    """Create each case's checkout and directory. Returns one status row per case.

    A case that is already prepared is left as it is, so agents' work in it is never lost."""
    rows = []
    for case in cases:
        case_dir = Path(eval_dir) / case_slug(case)
        existing = case_dir / "case.json"
        if existing.exists():
            done = json.loads(existing.read_text(encoding="utf-8"))
            if "checkout" in done and Path(done["checkout"]).is_dir():
                rows.append(done)
                continue
            # A checkout deleted since (e.g. to free disk space) is prepared again (#41).
        case_dir.mkdir(parents=True, exist_ok=True)
        row: dict[str, Any] = {"case_id": case.case_id, "case_dir": str(case_dir.resolve())}
        try:
            checkout = prepare_checkout(source, case, workspace_root)
        except (
            subprocess.CalledProcessError,
            subprocess.TimeoutExpired,
            OSError,
            UnsupportedProject,
        ) as exc:
            # One slow install must not stop the cases after it.
            stderr = getattr(exc, "stderr", None)
            detail = stderr if isinstance(stderr, str) and stderr else str(exc)
            row["setup_error"] = setup_error_text(exc, detail)
        else:
            hide_git(checkout)
            row["checkout"] = str(checkout)
            prompt = issue_prompt(case.case_id, case.issue_title, case.issue_body, checkout)
            (case_dir / "task.md").write_text(prompt, encoding="utf-8")
        (case_dir / "case.json").write_text(json.dumps(row, indent=1), encoding="utf-8")
        rows.append(row)
    return rows


def hide_git(checkout: Path) -> None:
    git = checkout / ".git"
    if git.exists():
        git.rename(checkout / HIDDEN_GIT)


def restore_git(checkout: Path) -> None:
    hidden = checkout / HIDDEN_GIT
    if hidden.exists():
        target = checkout / ".git"
        if target.exists():
            shutil.rmtree(target) if target.is_dir() else target.unlink()
        hidden.rename(target)


def run_tool(case_dir: str | Path, name: str, args: dict[str, Any]) -> dict[str, Any]:
    """Run one pipeline tool for a case; log the call (and any reproduction) in its directory."""
    case_dir = Path(case_dir)
    info = json.loads((case_dir / "case.json").read_text(encoding="utf-8"))
    if "checkout" not in info:
        return {"status": "error", "error": "this case has no checkout (setup failed)"}
    required = info.get("sandbox")
    if name in ("run_reproduction", "try_fix") and required and get_settings().sandbox != required:
        # A live (shadow) case runs a test shaped by an untrusted issue: only in its sandbox.
        return {
            "status": "error",
            "error": f"this case's tests run only in the {required} sandbox: "
            f"run the tool with SANDBOX={required}",
        }
    args = {**args, "repo_dir": info["checkout"]} if name in TOOL_NAMES else args
    result = call_tool(name, args)
    shown = {k: v for k, v in args.items() if k != "test_code"}
    _append(case_dir / TOOL_LOG, {"tool": name, "args": shown, "status": result.get("status")})
    if name == "run_reproduction":
        if result.get("status") == "ok":
            result["result"]["test_code"] = args.get("test_code", "")
        _append(case_dir / REPRO_LOG, result)
    return result


TOOL_NAMES = {"find_code", "search_code", "read_file", "run_reproduction", "try_fix"}


def review_prompt(case_dir: str | Path) -> str:
    """The reviewer's task for the case's last attempt, exactly as the team builds it."""
    case_dir = Path(case_dir)
    attempts = [r["result"] for r in _read_jsonl(case_dir / REPRO_LOG) if r.get("status") == "ok"]
    if not attempts or attempts[-1]["verdict"] != "reproduced":
        raise ValueError("the last attempt was not verified by the sandbox; nothing to review")
    attempt = attempts[-1]
    prompt = (case_dir / "task.md").read_text(encoding="utf-8")
    reviews = sorted(case_dir.glob("review-*.json"), key=lambda p: int(p.stem.split("-")[1]))
    rejected = [json.loads(p.read_text(encoding="utf-8")) for p in reviews]
    rejected = [r for r in rejected if not r.get("accept")]
    return (
        f"{agents.REVIEWER_SYSTEM}\n\n---\n\n{prompt}\n\nCandidate test ({attempt['test_path']}):\n"
        f"```{report.code_language(attempt['test_path'])}\n{attempt.get('test_code', '')}\n```\n\n"
        f"Sandbox verdict: {attempt['verdict']} (runs: {', '.join(attempt['runs'])}).\n"
        f"Output of the last run:\n```\n{attempt.get('last_output_tail', '')}\n```"
        + agents.earlier_reviews(rejected)
    )


def report_facts(case_dir: str | Path) -> dict[str, Any]:
    """The facts the team hands its reporter, rebuilt from the case directory."""
    from ..team import final_result

    case_dir = Path(case_dir)
    run = load_run(case_dir)
    facts: dict[str, Any] = {"triage": run.triage}
    if run.triage is not None and run.triage.get("label") == "bug":
        give_up = case_dir / "give_up.json"
        reviews = sorted(case_dir.glob("review-*.json"), key=lambda p: int(p.stem.split("-")[1]))
        facts["reproduction"] = {
            "rounds": max(1, len(reviews)),
            "gave_up": json.loads(give_up.read_text(encoding="utf-8"))
            if give_up.exists()
            else None,
            "review": json.loads(reviews[-1].read_text(encoding="utf-8")) if reviews else None,
        }
    facts["result"] = final_result(run)
    return facts


def report_prompt(case_dir: str | Path) -> str:
    """The reporter's task for a case, exactly as the team builds it."""
    case_dir = Path(case_dir)
    prompt = (case_dir / "task.md").read_text(encoding="utf-8")
    return (
        f"{agents.REPORTER_SYSTEM}\n\n---\n\n{prompt}\n\n"
        "Facts (from the pipeline, verified where it says so):\n"
        + json.dumps(report_facts(case_dir), indent=1)
    )


def load_run(case_dir: str | Path) -> AgentRun:
    """What the agents did for one case, from the logs and hand-offs in its directory."""
    case_dir = Path(case_dir)
    run = AgentRun()
    run.repro_results = _read_jsonl(case_dir / REPRO_LOG)
    run.trace = [
        f"[tool] {row['tool']}({', '.join(f'{k}={str(v)[:40]!r}' for k, v in row['args'].items())})"
        for row in _read_jsonl(case_dir / TOOL_LOG)
    ]
    triage = case_dir / "triage.json"
    run.triage = json.loads(triage.read_text(encoding="utf-8")) if triage.exists() else None
    reviews = sorted(case_dir.glob("review-*.json"), key=lambda p: int(p.stem.split("-")[1]))
    if reviews:
        last = json.loads(reviews[-1].read_text(encoding="utf-8"))
        run.accepted = bool(last["accept"])
        run.tighten = str(last.get("tighten") or "") if run.accepted else ""
    run.gave_up = (case_dir / "give_up.json").exists()
    report = case_dir / "report.json"
    if report.exists():
        from ..team import final_result, render_report

        run.report = json.loads(report.read_text(encoding="utf-8"))
        run.final_text = render_report(run, final_result(run))
    if run.triage is None:
        run.stopped = "triage_missing"
    run.cost_unpriced = True  # agents outside this process report no token counts here
    return run


def score(
    cases: list[Case],
    source: str | Path,
    eval_dir: str | Path,
    out: str | Path,
    settings: Settings,
    log: Any = print,
) -> list[CaseResult]:
    """Score every case like a backtest, from what the agents left in `eval_dir`."""
    del source  # the checkouts already exist; kept for symmetry with backtest run
    dirs = {case.case_id: Path(eval_dir) / case_slug(case) for case in cases}

    def prepared(case: Case) -> Path:
        info = json.loads((dirs[case.case_id] / "case.json").read_text(encoding="utf-8"))
        if "checkout" not in info:
            raise OSError(info.get("setup_error", "setup failed"))
        checkout = Path(info["checkout"])
        restore_git(checkout)
        return checkout

    def ran(case: Case, checkout: Path, settings: Settings) -> AgentRun:
        return load_run(dirs[case.case_id])

    return run_backtest(cases, out, prepared, ran, settings, log=log)


def status(eval_dir: str | Path) -> list[dict[str, Any]]:
    """One row per case directory: what has been done so far."""
    rows = []
    for case_json in sorted(Path(eval_dir).glob("*/case.json")):
        case_dir = case_json.parent
        info = json.loads(case_json.read_text(encoding="utf-8"))
        attempts = [r for r in _read_jsonl(case_dir / REPRO_LOG) if r.get("status") == "ok"]
        triage = case_dir / "triage.json"
        rows.append(
            {
                "case_id": info["case_id"],
                "setup_error": "setup_error" in info,
                "label": json.loads(triage.read_text())["label"] if triage.exists() else None,
                "attempts": len(attempts),
                "last_verdict": attempts[-1]["result"]["verdict"] if attempts else None,
                "reviews": len(list(case_dir.glob("review-*.json"))),
                "gave_up": (case_dir / "give_up.json").exists(),
            }
        )
    return rows


def _append(path: Path, row: dict[str, Any]) -> None:
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(row, ensure_ascii=False, default=str) + "\n")


def _read_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    lines = path.read_text(encoding="utf-8").splitlines()
    return [json.loads(line) for line in lines if line.strip()]
