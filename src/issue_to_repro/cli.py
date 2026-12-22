"""Command line: `issue-to-repro reproduce | dataset build | backtest run|report | demo run|report | ...`."""

import argparse
import re
import sys
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from pathlib import Path

ISSUE_REF = re.compile(r"^(?P<repo>[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+)#(?P<number>\d+)$")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="issue-to-repro")
    commands = parser.add_subparsers(dest="command", required=True)

    reproduce = commands.add_parser("reproduce", help="Reproduce one GitHub issue")
    reproduce.add_argument("issue", help="GitHub issue, e.g. owner/name#123")
    reproduce.add_argument(
        "--checkout", required=True, help="Local checkout of the repo (under WORKSPACE_ROOT)"
    )
    reproduce.add_argument(
        "--dry-run", action="store_true", help="Show the agent team without calling any model"
    )

    dataset = commands.add_parser("dataset", help="Backtest datasets")
    dataset_commands = dataset.add_subparsers(dest="dataset_command", required=True)
    build = dataset_commands.add_parser("build", help="Mine fixed issues into a JSONL dataset")
    build.add_argument("--repo", required=True, help="owner/name of the mined repository")
    build.add_argument("--checkout", required=True, help="Clone of --repo with full history")
    build.add_argument("--since", default="2019-01-01", help="Only fixes after this date")
    build.add_argument("--out", required=True, help="Output .jsonl path")

    backtest = commands.add_parser("backtest", help="Replay a dataset and score the agents")
    backtest_commands = backtest.add_subparsers(dest="backtest_command", required=True)
    run = backtest_commands.add_parser(
        "run", help="Run the agent team on dataset cases (calls Claude)"
    )
    run.add_argument("--dataset", required=True, help="Dataset .jsonl")
    run.add_argument("--source", required=True, help="Full clone of the dataset's repository")
    run.add_argument("--out", required=True, help="Results .jsonl (appended; reruns resume)")
    run.add_argument("--issues", help="Comma-separated issue numbers to run (default: all)")
    run.add_argument("--limit", type=int, help="Run at most this many cases")
    run.add_argument("--trace", help="Write OpenTelemetry spans here (JSON lines)")
    for name, text in [
        ("prepare", "Build checkouts and case directories for agents run outside this process"),
        ("score", "Score case directories filled by such agents, like a backtest"),
    ]:
        sub = backtest_commands.add_parser(name, help=text)
        sub.add_argument("--dataset", required=True, help="Dataset .jsonl")
        sub.add_argument("--source", required=True, help="Full clone of the dataset's repository")
        sub.add_argument("--eval-dir", required=True, help="One directory per case goes here")
        sub.add_argument("--issues", help="Comma-separated issue numbers (default: all)")
        sub.add_argument("--limit", type=int, help="At most this many cases")
        if name == "score":
            sub.add_argument("--out", required=True, help="Results .jsonl (appended)")
    review = backtest_commands.add_parser("review-prompt", help="Print a case's reviewer task")
    review.add_argument("--case-dir", required=True)
    reporter = backtest_commands.add_parser("report-prompt", help="Print a case's reporter task")
    reporter.add_argument("--case-dir", required=True)
    status = backtest_commands.add_parser("status", help="Progress of each case directory")
    status.add_argument("--eval-dir", required=True)
    estimate = backtest_commands.add_parser(
        "estimate", help="Estimate the team's API cost and model time for agent-run cases"
    )
    estimate.add_argument(
        "--case-dir", action="append", required=True, help="An agent-run case directory; repeat"
    )
    estimate.add_argument("--out", help="Also write one JSON line per case here")
    overlap = backtest_commands.add_parser(
        "overlap", help="Flag confirmed tests that nearly copy the maintainers' own test"
    )
    overlap.add_argument("--dataset", required=True, help="Dataset .jsonl")
    overlap.add_argument("--source", required=True, help="Full clone of the dataset's repository")
    overlap.add_argument("--results", required=True, help="Results .jsonl")
    overlap.add_argument("--out", help="Also write the results here with the overlap added")
    usage = backtest_commands.add_parser(
        "usage", help="Measured cost and time per issue and per agent, as Markdown"
    )
    usage.add_argument("--results", nargs="+", required=True, help="Results .jsonl files")
    report = backtest_commands.add_parser("report", help="Summarise a results file as Markdown")
    report.add_argument("--results", required=True, help="Results .jsonl")
    report.add_argument("--title", default="Backtest results")
    report.add_argument("--out", help="Write Markdown here instead of printing it")

    tool = commands.add_parser("tool", help="Run one agent tool for a prepared case directory")
    tool.add_argument(
        "name", choices=["find_code", "search_code", "read_file", "run_reproduction", "try_fix"]
    )
    tool.add_argument("--case-dir", required=True, help="From `backtest prepare`")
    tool.add_argument("--args", default="{}", help="Tool arguments as JSON (repo_dir is filled in)")
    tool.add_argument("--test-file", help="run_reproduction: read test_code from this file")

    demo = commands.add_parser("demo", help="Run the agents on filed issues with reference fixes")
    demo_commands = demo.add_subparsers(dest="demo_command", required=True)
    demo_run = demo_commands.add_parser("run", help="Reproduce each issue, check against the fix")
    demo_run.add_argument("--repo", required=True, help="owner/name of the demo repository")
    demo_run.add_argument("--issues", required=True, help="Markdown file of frozen issue texts")
    demo_run.add_argument("--fix", required=True, help="Fix files, laid out like the checkout")
    demo_run.add_argument("--out", required=True, help="Results .jsonl (appended; reruns resume)")
    demo_run.add_argument("--only", help="Comma-separated issue numbers to run (default: all)")
    demo_report = demo_commands.add_parser("report", help="Summarise demo results as Markdown")
    demo_report.add_argument("--repo", required=True, help="owner/name, for issue links")
    demo_report.add_argument("--results", required=True, help="Results .jsonl from demo run")
    demo_report.add_argument("--title", default="Demo results")
    demo_report.add_argument("--out", help="Write Markdown here instead of printing it")

    bench_cmd = commands.add_parser("bench", help="Benchmark tasks from verified reproductions")
    bench_commands = bench_cmd.add_subparsers(dest="bench_command", required=True)
    bench_export = bench_commands.add_parser(
        "export", help="Write one task per verified reproduction (no model calls)"
    )
    bench_export.add_argument("--dataset", required=True, help="Dataset .jsonl the runs used")
    bench_export.add_argument("--source", required=True, help="Full clone of the repository")
    bench_export.add_argument(
        "--results",
        action="append",
        required=True,
        help="Backtest results .jsonl; repeat to merge runs (earlier files win per issue)",
    )
    bench_export.add_argument("--out", required=True, help="Tasks .jsonl")
    bench_verify = bench_commands.add_parser(
        "verify", help="Re-prove each task: fails at base, passes with the fix (no model calls)"
    )
    bench_verify.add_argument("--tasks", required=True, help="Tasks .jsonl")
    bench_verify.add_argument("--source", required=True, help="Full clone of the repository")
    bench_verify.add_argument("--only", help="Comma-separated issue numbers (default: all)")
    bench_verify.add_argument("--out", help="Also write per-task checks here (.jsonl)")

    trial = commands.add_parser(
        "trial", help="Try the team on a repository's own fixed issues (nothing posted)"
    )
    trial_commands = trial.add_subparsers(dest="trial_command", required=True)
    trial_plan = trial_commands.add_parser("plan", help="Pick the issues and state the cost")
    trial_plan.add_argument("--repo", required=True, help="owner/name")
    trial_plan.add_argument("--checkout", required=True, help="Clone of --repo with full history")
    trial_plan.add_argument("--out-dir", required=True, help="Where to write the plan")
    trial_plan.add_argument("--issues", type=int, default=10, help="How many fixed issues")
    trial_plan.add_argument("--since", default="2019-01-01", help="Only fixes after this date")
    trial_plan.add_argument("--summary", help="Also write the plan as Markdown here")
    trial_run = trial_commands.add_parser("run", help="Run a plan under a spending limit")
    trial_run.add_argument("--plan-dir", required=True)
    trial_run.add_argument("--source", required=True, help="Clone of the repository")
    trial_run.add_argument("--max-usd", type=float, help="Spending limit in US dollars")
    trial_run.add_argument("--summary", help="Also write the result as Markdown here")
    shadow = commands.add_parser("shadow", help="Shadow mode on real open issues (nothing posted)")
    shadow_commands = shadow.add_subparsers(dest="shadow_command", required=True)
    shadow_run = shadow_commands.add_parser(
        "run", help="Pick recent bug reports and reproduce them (needs SANDBOX=docker)"
    )
    shadow_run.add_argument("--config", required=True, help="JSON with repos and selection limits")
    shadow_run.add_argument("--out", required=True, help="Results .jsonl (appended; reruns resume)")
    shadow_run.add_argument("--repos", help="Comma-separated subset of the config's repos")
    shadow_run.add_argument("--per-repo", type=int, help="Override the config's per_repo")
    shadow_run.add_argument(
        "--skip-tried", help="Folder of earlier results (.jsonl); issues found there are skipped"
    )
    shadow_prep = shadow_commands.add_parser(
        "prepare", help="Case directories for agents outside this process (docker sandbox only)"
    )
    shadow_prep.add_argument("--config", required=True, help="JSON with repos and selection limits")
    shadow_prep.add_argument("--eval-dir", required=True, help="Where to write case directories")
    shadow_prep.add_argument("--repos", help="Comma-separated subset of the config's repos")
    shadow_prep.add_argument("--per-repo", type=int, help="Override the config's per_repo")
    shadow_prep.add_argument("--skip-tried", help="Folder of earlier results; skip their issues")
    shadow_collect = shadow_commands.add_parser(
        "collect", help="Result rows from the case directories that `shadow prepare` wrote"
    )
    shadow_collect.add_argument("--eval-dir", required=True)
    shadow_collect.add_argument("--out", required=True, help="Results .jsonl (overwritten)")
    shadow_collect.add_argument("--models", default="claude agents", help="Recorded as models")
    shadow_report = shadow_commands.add_parser("report", help="Summarise shadow results")
    shadow_report.add_argument("--results", required=True, help="Results .jsonl from shadow run")
    shadow_report.add_argument("--title", default="Shadow run")
    shadow_report.add_argument("--out", help="Write Markdown here instead of printing it")

    trace_cmd = commands.add_parser("trace", help="Analyse OpenTelemetry span files")
    trace_commands = trace_cmd.add_subparsers(dest="trace_command", required=True)
    trace_report = trace_commands.add_parser("report", help="Per-agent / per-case breakdown")
    trace_report.add_argument("--trace", required=True, help="Span file from backtest run --trace")
    trace_report.add_argument("--title", default="Trace report")
    trace_report.add_argument("--out", help="Write Markdown here instead of printing it")

    dash = commands.add_parser("dashboard", help="Render an HTML dashboard from results")
    dash.add_argument(
        "--run",
        action="append",
        required=True,
        metavar="LABEL=RESULTS.jsonl",
        help="A backtest results file and its label; repeat for each run",
    )
    dash.add_argument("--retrieval", help="Rows from retrieval benchmark (.jsonl)")
    dash.add_argument("--trace", help="Span file to show the per-agent breakdown for")
    dash.add_argument("--out", required=True, help="Output .html")

    action = commands.add_parser("action", help="GitHub Actions: /repro and /repro post")
    action_commands = action.add_subparsers(dest="action_command", required=True)
    action_check = action_commands.add_parser(
        "check", help="Print the /repro request in an issue_comment event as JSON"
    )
    action_check.add_argument("--event", required=True, help="The event file ($GITHUB_EVENT_PATH)")
    action_run = action_commands.add_parser(
        "run", help="Run the team on the event's issue (needs SANDBOX=docker)"
    )
    action_run.add_argument("--event", required=True, help="The event file ($GITHUB_EVENT_PATH)")
    action_run.add_argument("--checkout", required=True, help="The repository's checkout")
    action_run.add_argument("--out", required=True, help="Folder for result.json and summary.md")
    action_run.add_argument(
        "--rehearse",
        metavar="SCRIPT",
        help="Rehearse with canned model replies from this script (no API key, no cost); "
        "fails unless the hand-written test is verified",
    )
    action_comment = action_commands.add_parser(
        "comment", help="Print the issue comment for a stored result"
    )
    action_comment.add_argument("--result", required=True, help="result.json from action run")
    action_comment.add_argument("--event", required=True, help="The /repro post event file")

    serve = commands.add_parser("serve", help="Run the GitHub webhook service")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8080)

    return parser


def main(argv: list[str] | None = None) -> None:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command == "reproduce":
        match = ISSUE_REF.match(args.issue)
        if not match:
            parser.error("issue must look like owner/name#123")
        _reproduce(match["repo"], int(match["number"]), args.checkout, args.dry_run)
    elif args.command == "dataset":
        _dataset_build(args.repo, args.checkout, args.since, args.out)
    elif args.command == "serve":
        _serve(args.host, args.port)
    elif args.command == "action":
        _action(args)
    elif args.command == "dashboard":
        _dashboard(args.run, args.retrieval, args.trace, args.out)
    elif args.command == "demo":
        if not ISSUE_REF.match(f"{args.repo}#1"):
            parser.error("--repo must look like owner/name")
        if args.demo_command == "run":
            _demo_run(args.repo, args.issues, args.fix, args.out, args.only)
        else:
            _demo_report(args.repo, args.results, args.title, args.out)
    elif args.command == "bench":
        if args.bench_command == "export":
            _bench_export(args.dataset, args.source, args.results, args.out)
        else:
            _bench_verify(args.tasks, args.source, args.only, args.out)
    elif args.command == "trial":
        if args.trial_command == "plan":
            _trial_plan(
                args.repo, args.checkout, args.out_dir, args.issues, args.since, args.summary
            )
        else:
            _trial_run(args.plan_dir, args.source, args.max_usd, args.summary)
    elif args.command == "shadow":
        if args.shadow_command == "run":
            _shadow_run(args.config, args.out, args.repos, args.per_repo, args.skip_tried)
        elif args.shadow_command == "prepare":
            _shadow_prepare(args.config, args.eval_dir, args.repos, args.per_repo, args.skip_tried)
        elif args.shadow_command == "collect":
            _shadow_collect(args.eval_dir, args.out, args.models)
        else:
            _shadow_report(args.results, args.title, args.out)
    elif args.command == "trace":
        _trace_report(args.trace, args.title, args.out)
    elif args.command == "tool":
        _tool(args.name, args.case_dir, args.args, args.test_file)
    elif args.backtest_command in ("prepare", "score"):
        _agent_eval(args)
    elif args.backtest_command == "report-prompt":
        from .backtest.agent_eval import report_prompt

        print(report_prompt(args.case_dir))
    elif args.backtest_command == "review-prompt":
        from .backtest.agent_eval import review_prompt

        print(review_prompt(args.case_dir))
    elif args.backtest_command == "status":
        import json

        from .backtest.agent_eval import status

        for row in status(args.eval_dir):
            print(json.dumps(row))
    elif args.backtest_command == "estimate":
        _estimate(args.case_dir, args.out)
    elif args.backtest_command == "overlap":
        _backtest_overlap(args.dataset, args.source, args.results, args.out)
    elif args.backtest_command == "usage":
        import json
        from pathlib import Path

        from .backtest.usage import usage_markdown

        rows = [
            json.loads(line)
            for path in args.results
            if Path(path).is_file()
            for line in Path(path).read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
        print(usage_markdown(rows))
    elif args.backtest_command == "run":
        _backtest_run(args.dataset, args.source, args.out, args.issues, args.limit, args.trace)
    else:
        _backtest_report(args.results, args.title, args.out)


def _reproduce(repo: str, number: int, checkout: str, dry_run: bool) -> None:
    from pathlib import Path

    from .backtest.runner import issue_prompt, run_prompt_team
    from .config import get_settings
    from .tools.github import fetch_issue

    settings = get_settings()
    team = {
        "triager": settings.triager_model,
        "reproducer": settings.reproducer_model,
        "reviewer": settings.reviewer_model,
        "reporter": settings.reporter_model,
    }
    print("Agent team: " + ", ".join(f"{role} ({model})" for role, model in team.items()))
    if dry_run:
        return
    issue = fetch_issue(repo, number)
    prompt = issue_prompt(f"{repo}#{number}", issue["title"], issue["body"], Path(checkout))
    run = run_prompt_team(prompt, settings)
    print(run.final_text or "(no report)")
    stopped = f", stopped: {run.stopped}" if run.stopped else ""
    print(
        f"\n[{run.llm_calls} model calls, {run.prompt_tokens + run.output_tokens} tokens, "
        f"about ${run.cost_usd or 0:.3f}{stopped}]",
        file=sys.stderr,
    )


def _tool(name: str, case_dir: str, args_json: str, test_file: str | None) -> None:
    import json
    from pathlib import Path

    from .backtest.agent_eval import run_tool

    args = json.loads(args_json)
    if not isinstance(args, dict):
        raise SystemExit("--args must be a JSON object")
    if test_file:
        args["test_code"] = Path(test_file).read_text(encoding="utf-8")
    print(json.dumps(run_tool(case_dir, name, args), indent=1, ensure_ascii=False))


def _estimate(case_dirs: list[str], out: str | None) -> None:
    import json
    from pathlib import Path

    from .backtest.estimate import Assumptions, estimate_case, summarize
    from .config import get_settings

    settings = get_settings()
    rows = [estimate_case(d, settings, Assumptions()) for d in case_dirs]
    if out:
        Path(out).write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    print(json.dumps(summarize(rows), indent=1))


def _agent_eval(args: argparse.Namespace) -> None:
    from .backtest import agent_eval
    from .backtest.dataset import read_jsonl
    from .config import get_settings

    cases = read_jsonl(args.dataset)
    if args.issues:
        wanted = {int(n) for n in args.issues.split(",")}
        cases = [c for c in cases if c.issue_number in wanted]
    cases = cases[: args.limit] if args.limit else cases
    settings = get_settings()
    if args.backtest_command == "prepare":
        for row in agent_eval.prepare(cases, args.source, args.eval_dir, settings.workspace_root):
            state = "setup_error" if "setup_error" in row else "ready"
            print(f"{row['case_id']}: {state} {row['case_dir']}")
    else:
        agent_eval.score(cases, args.source, args.eval_dir, args.out, settings)


def _dataset_build(repo: str, checkout: str, since: str, out: str) -> None:
    from .backtest.dataset import build_dataset, write_jsonl

    cases, skipped = build_dataset(repo, checkout, since=since)
    written = write_jsonl(cases, out)
    for skip in skipped:
        print(f"skipped #{skip.issue_number}: {skip.reason}", file=sys.stderr)
    print(f"wrote {written} cases to {out} ({len(skipped)} skipped)")


def _backtest_run(
    dataset: str,
    source: str,
    out: str,
    issues: str | None,
    limit: int | None,
    trace_path: str | None = None,
) -> None:
    from .backtest.dataset import read_jsonl
    from .backtest.runner import default_prepare, run_backtest
    from .config import get_settings

    cases = read_jsonl(dataset)
    if issues:
        wanted = {int(n) for n in issues.split(",")}
        cases = [c for c in cases if c.issue_number in wanted]
    cases = cases[:limit] if limit else cases
    workspace = get_settings().workspace_root
    provider = None
    if trace_path:
        from .observability.tracing import configure_tracing

        provider = configure_tracing(trace_path)
    try:
        run_backtest(cases, out, default_prepare(source, workspace))
    finally:
        if provider is not None:
            provider.shutdown()


def _demo_run(repo: str, issues_file: str, fix: str, out: str, only: str | None) -> None:
    from pathlib import Path

    from .backtest.checkout import prepare_live_checkout
    from .backtest.demo import parse_issues, run_demo
    from .backtest.runner import run_prompt_team
    from .config import get_settings

    settings = get_settings()
    issues = parse_issues(Path(issues_file).read_text(encoding="utf-8"))
    if only:
        wanted = {int(n) for n in only.split(",")}
        issues = [i for i in issues if i.number in wanted]

    def prepare(name: str, number: int) -> Path:
        return prepare_live_checkout(name, number, settings.workspace_root)

    results = run_demo(repo, issues, Path(fix), Path(out), prepare, run_prompt_team, settings)
    for r in results:
        print(
            f"#{r.issue}: {r.verdict} fail_to_pass={r.fail_to_pass} calls={r.llm_calls} "
            f"tokens={r.tokens} {r.latency_s}s stopped={r.stopped}"
        )


def _demo_report(repo: str, results: str, title: str, out: str | None) -> None:
    from pathlib import Path

    from .backtest.demo import load_results, render_markdown

    markdown = render_markdown(load_results(Path(results)), repo, title)
    if out:
        Path(out).write_text(markdown, encoding="utf-8")
        print(f"wrote {out}")
    else:
        print(markdown, end="")


def _bench_export(dataset: str, source: str, results: list[str], out: str) -> None:
    from pathlib import Path

    from .backtest.dataset import read_jsonl
    from .bench.tasks import export_tasks, write_tasks

    tasks = export_tasks(read_jsonl(dataset), [Path(r) for r in results], source)
    print(f"wrote {write_tasks(tasks, out)} tasks to {out}")


def _bench_verify(tasks_file: str, source: str, only: str | None, out: str | None) -> None:
    import json
    from dataclasses import asdict
    from pathlib import Path

    from .backtest.checkout import prepare_worktree
    from .bench.tasks import BenchTask, read_tasks
    from .bench.verify import verify_tasks
    from .config import get_settings

    tasks = read_tasks(tasks_file)
    if only:
        wanted = {int(n) for n in only.split(",")}
        tasks = [t for t in tasks if t.issue_number in wanted]
    root = Path(get_settings().workspace_root) / "bench"

    def prepare(task: BenchTask) -> Path:
        return prepare_worktree(source, task.base_commit, root / task.instance_id)

    checks = verify_tasks(tasks, prepare)
    for check in checks:
        status = "ok" if check.ok else f"FAILED: {check.error}"
        print(f"{check.instance_id}: {status} ({check.latency_s}s)")
    if out:
        lines = "".join(json.dumps(asdict(c)) + "\n" for c in checks)
        Path(out).write_text(lines, encoding="utf-8")
    failed = sum(1 for c in checks if not c.ok)
    print(f"{len(checks) - failed}/{len(checks)} tasks verified")
    if failed or not checks:
        raise SystemExit(1)


def _shadow_candidates(
    config_path: str,
    out: str | None,
    repos: str | None,
    per_repo: int | None,
    skip_tried: str | None,
) -> list[Any]:
    """The open issues to try: the newest candidates per repository not tried before."""
    from dataclasses import replace
    from pathlib import Path

    from .shadow.run import done_issues, load_results
    from .shadow.select import load_config, select_issues
    from .tools.github import list_open_issues

    config = load_config(config_path)
    if per_repo is not None:
        config = replace(config, per_repo=per_repo)
    chosen_repos = config.repos
    if repos:
        wanted = repos.split(",")
        unknown = set(wanted) - set(config.repos)
        if unknown:
            raise SystemExit(f"not in the config: {sorted(unknown)}")
        chosen_repos = tuple(r for r in config.repos if r in wanted)
    done = done_issues(load_results(Path(out))) if out else set()
    if skip_tried:
        folder = Path(skip_tried)
        if not folder.is_dir():
            raise SystemExit(f"--skip-tried: no such folder {skip_tried}")
        for earlier in sorted(folder.glob("*.jsonl")):
            done |= done_issues(load_results(earlier))
        print(f"skipping {len(done)} issues tried before")
    candidates = []
    for repo in chosen_repos:
        picked = select_issues(repo, list_open_issues(repo), config, done)
        print(f"{repo}: {[c.number for c in picked]}")
        candidates += picked
    return candidates


def _shadow_run(
    config_path: str,
    out: str,
    repos: str | None,
    per_repo: int | None,
    skip_tried: str | None = None,
) -> None:
    from pathlib import Path

    from .backtest.checkout import prepare_live_checkout
    from .backtest.runner import run_prompt_team
    from .config import get_settings
    from .shadow.run import run_shadow

    settings = get_settings()
    if settings.sandbox != "docker":
        raise SystemExit("shadow runs execute untrusted code: set SANDBOX=docker")
    candidates = _shadow_candidates(config_path, out, repos, per_repo, skip_tried)
    results_path = Path(out)

    def prepare(name: str, number: int) -> Path:
        return prepare_live_checkout(name, number, settings.workspace_root)

    results_path.parent.mkdir(parents=True, exist_ok=True)
    for r in run_shadow(candidates, results_path, prepare, run_prompt_team, settings):
        print(
            f"{r.repo}#{r.issue}: {r.classification} {r.verdict} calls={r.llm_calls} "
            f"tokens={r.tokens} {r.latency_s}s stopped={r.stopped} error={r.error}"
        )


def _shadow_prepare(
    config_path: str,
    eval_dir: str,
    repos: str | None,
    per_repo: int | None,
    skip_tried: str | None,
) -> None:
    from pathlib import Path

    from .backtest.checkout import prepare_live_checkout
    from .config import get_settings
    from .shadow.run import prepare_eval

    settings = get_settings()
    if settings.sandbox != "docker":
        raise SystemExit("shadow runs execute untrusted code: set SANDBOX=docker")
    candidates = _shadow_candidates(config_path, None, repos, per_repo, skip_tried)

    def prepare(name: str, number: int) -> Path:
        return prepare_live_checkout(name, number, settings.workspace_root)

    from .tools.github import discussion_or_none

    for row in prepare_eval(candidates, Path(eval_dir), prepare, settings, discussion_or_none):
        state = "setup_error" if "setup_error" in row else "ready"
        print(f"{row['case_id']}: {state} {row['case_dir']}")


def _shadow_collect(eval_dir: str, out: str, models: str) -> None:
    import json
    from dataclasses import asdict
    from pathlib import Path

    from .shadow.run import collect_eval

    rows = collect_eval(Path(eval_dir), models)
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    Path(out).write_text("".join(json.dumps(asdict(r)) + "\n" for r in rows), encoding="utf-8")
    print(f"{len(rows)} results written to {out}")


def _trial_plan(
    repo: str, checkout: str, out_dir: str, issues: int, since: str, summary: str | None
) -> None:
    from pathlib import Path

    from . import trial
    from .backtest.dataset import build_dataset
    from .config import get_settings

    if issues < 1:
        raise SystemExit("--issues must be at least 1")
    cases, _ = build_dataset(repo, checkout, since=since, newest=issues)
    plan = trial.make_plan(repo, cases, get_settings())
    trial.write_plan(plan, cases, Path(out_dir))
    markdown = trial.plan_markdown(plan)
    if summary:
        Path(summary).write_text(markdown, encoding="utf-8")
    print(markdown, end="")


def _trial_run(plan_dir: str, source: str, max_usd: float | None, summary: str | None) -> None:
    from pathlib import Path

    from . import trial
    from .backtest.report import load_results
    from .config import get_settings

    folder = Path(plan_dir)
    try:
        trial.run_trial(folder, source, max_usd, get_settings())
    except (ValueError, RuntimeError) as exc:
        raise SystemExit(str(exc)) from None
    plan, _ = trial.read_plan(folder)
    results_path = folder / trial.RESULTS_FILE
    results = load_results(results_path) if results_path.exists() else []
    markdown = trial.trial_markdown(plan, results)
    if summary:
        Path(summary).write_text(markdown, encoding="utf-8")
    print(markdown, end="")


def _shadow_report(results: str, title: str, out: str | None) -> None:
    from pathlib import Path

    from .shadow.run import load_results, render_markdown

    rows = load_results(Path(results))
    if not rows:
        raise SystemExit(f"no results in {results}")
    markdown = render_markdown(rows, title)
    if out:
        Path(out).write_text(markdown, encoding="utf-8")
        print(f"wrote {out}")
    else:
        print(markdown, end="")


def _backtest_overlap(dataset: str, source: str, results: str, out: str | None) -> None:
    import json
    from pathlib import Path

    from .backtest.dataset import read_jsonl
    from .backtest.overlap import maintainer_overlap
    from .backtest.report import load_results

    cases = {case.case_id: case for case in read_jsonl(dataset)}
    rows = load_results(results)
    for row in rows:
        case = cases.get(row["case_id"])
        if row["fail_to_pass"] is not True or case is None or not row.get("test_code"):
            continue
        copied = maintainer_overlap(source, case, row["test_code"])
        row["copied_share"], row["near_copy"] = copied.share, copied.near_copy
        summary = {"case_id": row["case_id"], "share": copied.share, "longest": copied.longest}
        print(json.dumps({**summary, "near_copy": copied.near_copy}))
    if out:
        lines = (json.dumps(row, ensure_ascii=False) + "\n" for row in rows)
        Path(out).write_text("".join(lines), encoding="utf-8")
        print(f"wrote {out}")


def _backtest_report(results: str, title: str, out: str | None) -> None:
    from pathlib import Path

    from .backtest.report import load_results, render_markdown

    markdown = render_markdown(load_results(results), title)
    if out:
        Path(out).write_text(markdown, encoding="utf-8")
        print(f"wrote {out}")
    else:
        print(markdown, end="")


def _action(args: argparse.Namespace) -> None:
    import json
    from dataclasses import asdict
    from pathlib import Path

    from . import action

    event = json.loads(Path(args.event).read_text(encoding="utf-8"))
    request = action.request_from_event(event)
    if args.action_command == "check":
        found = asdict(request) | {"maintainer": request.from_maintainer} if request else {}
        print(json.dumps(found))
        return
    if request is None:
        raise SystemExit("the event is not a /repro comment on an issue")
    if args.action_command == "comment":
        stored = action.load_result(Path(args.result), request.repo, request.issue)
        print(action.comment_body(stored, request.actor))
        return

    from collections.abc import Callable

    from .backtest.checkout import install_checkout
    from .backtest.runner import AgentRun, run_prompt_team
    from .config import Settings, get_settings

    settings = get_settings()
    checkout = Path(args.checkout).resolve()
    from .tools.github import discussion_or_none

    run_prompt: Callable[[str, Settings], AgentRun] = run_prompt_team
    if args.rehearse:
        from . import rehearsal

        run_prompt = rehearsal.run_prompt(rehearsal.load_script(Path(args.rehearse)), checkout)
    ran = action.run_issue(
        request,
        checkout,
        settings,
        install=install_checkout,
        run_prompt=run_prompt,
        discussion=discussion_or_none(request.repo, request.issue),
    )
    out = Path(args.out)
    action.write_result(ran, out)
    text = action.summary(asdict(ran))
    (out / "summary.md").write_text(text + "\n", encoding="utf-8")
    print(text)
    if args.rehearse and not ran.verified:
        raise SystemExit(
            f"rehearsal failed: the hand-written test was not verified (verdict {ran.verdict}, "
            f"stopped {ran.stopped})"
        )


def _serve(host: str, port: int) -> None:
    import uvicorn

    from .backtest.checkout import prepare_live_checkout
    from .backtest.runner import run_prompt_team
    from .config import get_settings
    from .service.app import create_app
    from .service.drafts import FileDraftStore
    from .service.github_app import GitHubApp
    from .service.worker import Deps, WorkerQueue, handle
    from .tools.github import fetch_issue

    s = get_settings()
    if not s.github_app_id or s.github_app_private_key is None:
        raise SystemExit("serve needs GITHUB_APP_ID and GITHUB_APP_PRIVATE_KEY")
    deps = Deps(
        store=FileDraftStore(f"{s.service_data_dir}/drafts"),
        github=GitHubApp(s.github_app_id, s.github_app_private_key.get_secret_value()),
        fetch=fetch_issue,
        prepare=lambda repo, n: prepare_live_checkout(repo, n, s.workspace_root),
        run=run_prompt_team,
        settings=s,
    )
    worker = WorkerQueue(lambda action: handle(action, deps))
    try:
        uvicorn.run(create_app(worker.put, s), host=host, port=port)
    finally:
        worker.stop()


def _dashboard(runs: list[str], retrieval: str | None, trace_path: str | None, out: str) -> None:
    import json
    from pathlib import Path

    from .backtest.report import load_results
    from .observability.dashboard import Run, render
    from .observability.tracing import load_spans

    parsed = []
    for item in runs:
        label, sep, path = item.partition("=")
        if not sep or not label or not path:
            raise SystemExit(f"--run must look like LABEL=results.jsonl, got {item!r}")
        parsed.append(Run(label, load_results(path)))
    retrieval_rows = (
        [json.loads(line) for line in Path(retrieval).read_text().splitlines() if line.strip()]
        if retrieval
        else None
    )
    spans = load_spans(trace_path) if trace_path else None
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    Path(out).write_text(render(parsed, retrieval_rows, spans), encoding="utf-8")
    print(f"wrote {out}")


def _trace_report(trace_path: str, title: str, out: str | None) -> None:
    from pathlib import Path

    from .observability.analyze import render_markdown
    from .observability.tracing import load_spans

    markdown = render_markdown(load_spans(trace_path), title)
    if out:
        Path(out).write_text(markdown, encoding="utf-8")
        print(f"wrote {out}")
    else:
        print(markdown, end="")


def _nonempty_lines(path: "Path") -> list[str]:
    if not path.exists():
        return []
    return [line for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
