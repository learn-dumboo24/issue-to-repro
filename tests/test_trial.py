"""The trial on a repository's own fixed issues: a free plan, then a run under a spending limit."""

import json
import sys

import pytest
from test_pricing_and_providers import CLAUDE, spending, two_cases

import issue_to_repro
from issue_to_repro import trial
from issue_to_repro.backtest import dataset
from issue_to_repro.backtest.mining import FixCommit
from issue_to_repro.config import Settings


def settings(**extra) -> Settings:
    return Settings(**CLAUDE, backtest_max_tokens=100_000, anthropic_max_tokens=16_000, **extra)


def test_the_plan_states_the_cost_and_spends_nothing(backtest_setup, tmp_path):
    cases, _, _ = two_cases(backtest_setup)
    plan = trial.make_plan("o/proj", cases, settings())
    # Worst case per issue: 100k at $2/M + 16k at $10/M = $0.36; two issues at the median $0.80.
    assert plan.issues == [12, 13] and plan.count == 2
    assert plan.expected_usd == 0.80 and plan.worst_case_per_issue_usd == 0.36
    assert plan.limit_for_all_usd == 0.80  # never below the expected spend
    text = trial.plan_markdown(plan)
    assert "#12, #13" in text and "about $0.80" in text and "Nothing has been spent" in text
    assert "`max_usd`" in text

    trial.write_plan(plan, cases, tmp_path / "trial")
    again, read = trial.read_plan(tmp_path / "trial")
    assert again == plan and [c.issue_number for c in read] == [12, 13]

    empty = trial.make_plan("o/proj", [], settings())
    assert empty.limit_for_all_usd == 0.0
    assert "No fixed issues were found" in trial.plan_markdown(empty)


def test_a_run_needs_a_limit_and_the_docker_sandbox(backtest_setup, tmp_path):
    cases, _, _ = two_cases(backtest_setup)
    folder = tmp_path / "trial"
    trial.write_plan(trial.make_plan("o/proj", cases, settings()), cases, folder)
    for limit in (None, 0.0):
        with pytest.raises(ValueError, match="spending limit"):
            trial.run_trial(folder, "src", limit, settings(sandbox="docker"))
    with pytest.raises(RuntimeError, match="SANDBOX=docker"):
        trial.run_trial(folder, "src", 5.0, settings())


def test_a_run_stops_at_the_limit_and_reports_per_issue(backtest_setup, tmp_path):
    cases, prepare, _ = two_cases(backtest_setup)
    folder = tmp_path / "trial"
    plan = trial.make_plan("o/proj", cases, settings())
    trial.write_plan(plan, cases, folder)
    # The settings say docker; the tests' own sandbox still runs locally (env unset).
    messages: list[str] = []
    results = trial.run_trial(
        folder, "src", 0.50, settings(sandbox="docker"), prepare, spending(100_000),
        log=messages.append,
    )  # fmt: skip
    assert [r.issue_number for r in results] == [12]  # $0.20 spent + $0.36 would pass $0.50
    assert any(m.startswith("spend cap") for m in messages)
    rows = [json.loads(line) for line in (folder / trial.RESULTS_FILE).read_text().splitlines()]
    text = trial.trial_markdown(plan, rows)
    assert text.startswith("# Trial on o/proj\n\n**1 of 1 issues got a test")
    assert "Spent about $0.20" in text and "1 planned issues did not run" in text
    assert "# Per issue" in text
    assert "did not run" not in trial.trial_markdown(
        trial.make_plan("o/proj", cases[:1], settings()), rows
    )
    assert trial.trial_markdown(plan, []).count("#") == 1


def test_build_dataset_can_look_up_only_the_newest_fixes(monkeypatch):
    fixes = [
        FixCommit(n, f"fix{n}", f"base{n}", f"2024-0{n}-01", f"Fix #{n}", ("a.py",), ())
        for n in (1, 2, 3)
    ]
    monkeypatch.setattr(dataset, "find_fix_commits", lambda checkout, since, resolve_pr: fixes)
    looked_up: list[int] = []

    def fetch(repo, number):
        looked_up.append(number)
        return {
            "url": "u", "title": f"Bug {number}", "body": "b", "labels": [],
            "created_at": "2024-01-01T00:00:00Z", "is_pull_request": number == 3,
        }  # fmt: skip

    cases, skipped = dataset.build_dataset("o/r", "x", fetch=fetch, newest=1)
    assert [c.issue_number for c in cases] == [2] and looked_up == [3, 2]
    assert [s.issue_number for s in skipped] == [3]


def run_cli(monkeypatch, *args):
    monkeypatch.setattr(sys, "argv", ["issue-to-repro", *args])
    issue_to_repro.main()


def test_trial_cli_plans_and_runs(monkeypatch, backtest_setup, tmp_path, capsys):
    cases, _, _ = two_cases(backtest_setup)
    monkeypatch.setattr(dataset, "build_dataset", lambda repo, checkout, since, newest: (cases, []))
    folder = tmp_path / "plan"
    summary = tmp_path / "plan.md"
    run_cli(
        monkeypatch, "trial", "plan", "--repo", "o/proj", "--checkout", "x",
        "--out-dir", str(folder), "--issues", "2", "--summary", str(summary),
    )  # fmt: skip
    assert "Trial plan for o/proj" in capsys.readouterr().out
    assert "#12, #13" in summary.read_text()
    with pytest.raises(SystemExit, match="at least 1"):
        run_cli(monkeypatch, "trial", "plan", "--repo", "o/proj", "--checkout", "x",
                "--out-dir", str(folder), "--issues", "0")  # fmt: skip

    with pytest.raises(SystemExit, match="spending limit"):
        run_cli(monkeypatch, "trial", "run", "--plan-dir", str(folder), "--source", "x")

    def fake_run(folder_, source, max_usd, settings_):
        from dataclasses import asdict

        from issue_to_repro.backtest.runner import CaseResult

        assert max_usd == 3.0
        row = CaseResult(
            case_id="o/proj#12", issue_number=12, verdict="reproduced", attempts=1,
            test_path="t.py", test_code="x", fail_to_pass=True, fix_runs=["passed"],
            llm_calls=3, prompt_tokens=1, output_tokens=1, latency_s=1.0, stopped=None,
            final_report="", models="m", cost_usd=0.4,
        )  # fmt: skip
        (folder_ / trial.RESULTS_FILE).write_text(json.dumps(asdict(row)) + "\n")
        return []

    monkeypatch.setattr(trial, "run_trial", fake_run)
    report = tmp_path / "report.md"
    run_cli(
        monkeypatch, "trial", "run", "--plan-dir", str(folder), "--source", "x",
        "--max-usd", "3", "--summary", str(report),
    )  # fmt: skip
    assert report.read_text().startswith("# Trial on o/proj\n\n**1 of 1 issues")
    assert "1 planned issues did not run" in capsys.readouterr().out
