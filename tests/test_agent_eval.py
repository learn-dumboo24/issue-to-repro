import json
import subprocess
import sys

import pytest
from conftest import git_only
from test_runner import FIXED_BEHAVIOUR, NEVER_PASSES

import issue_to_repro
from issue_to_repro.backtest import agent_eval
from issue_to_repro.backtest.checkout import prepare_checkout
from issue_to_repro.backtest.dataset import write_jsonl
from issue_to_repro.config import Settings

BUG = {
    "label": "bug",
    "evidence": "e",
    "summary": "s",
    "locations": ["pkg/core.py:1"],
    "missing": "",
}


@pytest.fixture
def prepared(backtest_setup, history, tmp_path, monkeypatch):
    case, _, out = backtest_setup
    repo = history[0]

    def fake_prepare(source, c, workspace_root):
        return prepare_checkout(source, c, workspace_root, run=git_only)

    monkeypatch.setattr(agent_eval, "prepare_checkout", fake_prepare)
    eval_dir = tmp_path / "eval"
    [row] = agent_eval.prepare([case], repo, eval_dir, tmp_path / "ws")
    return case, repo, eval_dir, row, out


def test_prepare_hides_git_and_writes_the_task(prepared):
    _, _, _, row, _ = prepared
    checkout = agent_eval.Path(row["checkout"])
    assert not (checkout / ".git").exists() and (checkout / agent_eval.HIDDEN_GIT).exists()
    task = (agent_eval.Path(row["case_dir"]) / "task.md").read_text()
    assert "o/proj#12" in task and str(checkout) in task


def test_prepare_leaves_prepared_cases_alone(prepared, monkeypatch, tmp_path):
    case, repo, eval_dir, row, _ = prepared
    monkeypatch.setattr(agent_eval, "prepare_checkout", lambda *a: pytest.fail("rebuilt"))
    assert agent_eval.prepare([case], repo, eval_dir, tmp_path / "ws") == [row]


def test_tools_are_logged_and_scoring_matches_a_backtest(prepared):
    case, repo, eval_dir, row, out = prepared
    case_dir = row["case_dir"]
    found = agent_eval.run_tool(case_dir, "search_code", {"query": "x ="})
    assert found["status"] == "ok"  # repo_dir is filled in from the case
    first = agent_eval.run_tool(
        case_dir,
        "run_reproduction",
        {"test_relpath": "test_issue_repro_12.py", "test_code": NEVER_PASSES},
    )
    assert first["result"]["verdict"] == "reproduced"
    agent_eval.run_tool(
        case_dir,
        "run_reproduction",
        {"test_relpath": "test_issue_repro_12.py", "test_code": FIXED_BEHAVIOUR},
    )
    review = agent_eval.review_prompt(case_dir)
    assert agent_eval.agents.REVIEWER_SYSTEM in review and "assert x == 2" in review
    assert "Earlier rounds" not in review
    (agent_eval.Path(case_dir) / "review-1.json").write_text(
        json.dumps({"accept": False, "reason": "wants a throwing storage", "fix": "throw"})
    )
    assert "Round 1: wants a throwing storage" in agent_eval.review_prompt(case_dir)
    (agent_eval.Path(case_dir) / "triage.json").write_text(json.dumps(BUG))
    (agent_eval.Path(case_dir) / "review-1.json").write_text(
        json.dumps({"accept": True, "reason": "r", "fix": ""})
    )
    [status] = agent_eval.status(eval_dir)
    assert status == {
        "case_id": "o/proj#12",
        "setup_error": False,
        "label": "bug",
        "attempts": 2,
        "last_verdict": "reproduced",
        "reviews": 1,
        "gave_up": False,
    }
    report_task = agent_eval.report_prompt(case_dir)
    assert agent_eval.agents.REPORTER_SYSTEM in report_task and '"verified": true' in report_task
    (agent_eval.Path(case_dir) / "report.json").write_text(
        json.dumps(
            {
                "outcome": "reproduced",
                "headline": "x is 1, expected 2.",
                "locations": ["pkg/core.py:1"],
                "tried": "",
                "missing": ["none"],
                "questions": [],
            }
        )
    )
    [result] = agent_eval.score([case], repo, eval_dir, out, Settings(), log=lambda m: None)
    assert result.final_report.startswith("**REPRODUCED:** x is 1, expected 2.")
    assert result.report is not None and result.report["locations"] == ["pkg/core.py:1"]
    assert result.verdict == "reproduced" and result.fail_to_pass is True
    assert result.accepted is True and result.label == "bug" and result.attempts == 2
    assert result.cost_usd is None  # no token counts from outside agents
    assert any(line.startswith("[tool] search_code") for line in result.trace)


def test_report_prompt_for_a_give_up(prepared):
    _, _, _, row, _ = prepared
    case_dir = agent_eval.Path(row["case_dir"])
    (case_dir / "triage.json").write_text(json.dumps(BUG))
    (case_dir / "give_up.json").write_text(json.dumps({"reason": "Windows only", "missing": ""}))
    facts = agent_eval.report_facts(case_dir)
    assert facts["reproduction"]["gave_up"]["reason"] == "Windows only"
    assert facts["result"] == {"verified": False, "verdict": "no_attempt"}


def test_review_prompt_needs_a_verified_attempt(prepared):
    _, _, _, row, _ = prepared
    with pytest.raises(ValueError, match="nothing to review"):
        agent_eval.review_prompt(row["case_dir"])


def test_setup_errors_are_kept_and_scored(backtest_setup, history, tmp_path, monkeypatch):
    case, _, out = backtest_setup

    def broken(source, c, workspace_root):
        raise subprocess.CalledProcessError(1, ["uv"], stderr="no wheel for py3.12")

    monkeypatch.setattr(agent_eval, "prepare_checkout", broken)
    [row] = agent_eval.prepare([case], history[0], tmp_path / "eval", tmp_path / "ws")
    assert "no wheel" in row["setup_error"]
    assert agent_eval.run_tool(row["case_dir"], "find_code", {"query": "x"})["status"] == "error"
    [result] = agent_eval.score([case], history[0], tmp_path / "eval", out, Settings())
    assert result.verdict == "setup_error" and "no wheel" in result.error


def test_missing_triage_is_recorded(prepared):
    _, _, _, row, _ = prepared
    run = agent_eval.load_run(row["case_dir"])
    assert run.stopped == "triage_missing" and run.accepted is None


def test_git_restore_replaces_a_stray_git_dir(tmp_path):
    (tmp_path / agent_eval.HIDDEN_GIT).write_text("gitdir: x")
    (tmp_path / ".git").mkdir()
    agent_eval.restore_git(tmp_path)
    assert (tmp_path / ".git").read_text() == "gitdir: x"
    agent_eval.restore_git(tmp_path)  # nothing hidden: no change
    assert (tmp_path / ".git").is_file()


def test_cli(prepared, monkeypatch, capsys, tmp_path):
    case, repo, eval_dir, row, out = prepared
    test_file = tmp_path / "t.py"
    test_file.write_text(FIXED_BEHAVIOUR)

    def cli(*args: str) -> str:
        monkeypatch.setattr(sys, "argv", ["issue-to-repro", *args])
        issue_to_repro.main()
        return capsys.readouterr().out

    shown = cli(
        "tool", "run_reproduction", "--case-dir", row["case_dir"],
        "--args", '{"test_relpath": "test_issue_repro_12.py"}', "--test-file", str(test_file),
    )  # fmt: skip
    assert '"verdict": "reproduced"' in shown
    with pytest.raises(SystemExit):
        cli("tool", "find_code", "--case-dir", row["case_dir"], "--args", "[1]")
    assert "Candidate test" in cli("backtest", "review-prompt", "--case-dir", row["case_dir"])
    assert "submit_report" in cli("backtest", "report-prompt", "--case-dir", row["case_dir"])
    assert '"attempts": 1' in cli("backtest", "status", "--eval-dir", str(eval_dir))
    dataset = tmp_path / "d.jsonl"
    write_jsonl([case], dataset)
    common = ["--dataset", str(dataset), "--source", str(repo), "--eval-dir", str(eval_dir)]
    cli("backtest", "score", *common, "--out", str(out), "--issues", "12", "--limit", "1")
    assert json.loads(out.read_text())["verdict"] == "reproduced"
    monkeypatch.setattr(
        agent_eval, "prepare_checkout", lambda s, c, w: (_ for _ in ()).throw(OSError("boom"))
    )
    fresh = ["--dataset", str(dataset), "--source", str(repo), "--eval-dir", str(tmp_path / "e2")]
    assert "setup_error" in cli("backtest", "prepare", *fresh)


def test_an_unsupported_test_runner_is_a_setup_error(
    backtest_setup, history, tmp_path, monkeypatch
):
    from issue_to_repro.backtest.node_env import UnsupportedProject

    case, _, _ = backtest_setup

    def node_test(source, c, workspace_root):
        raise UnsupportedProject("no package.json in the checkout names vitest or jest")

    monkeypatch.setattr(agent_eval, "prepare_checkout", node_test)
    [row] = agent_eval.prepare([case], history[0], tmp_path / "eval", tmp_path / "ws")
    assert row["setup_error"].startswith("UnsupportedProject: no package.json")


def test_prepare_records_an_install_timeout_and_goes_on(
    backtest_setup, history, monkeypatch, tmp_path
):
    case, _, _ = backtest_setup
    calls = []

    def slow_install(source, c, workspace_root):
        calls.append(c.case_id)
        raise subprocess.TimeoutExpired(["npm", "ci"], 900, stderr=b"partial")

    monkeypatch.setattr(agent_eval, "prepare_checkout", slow_install)
    rows = agent_eval.prepare([case, case], history[0], tmp_path / "eval", tmp_path / "ws")
    assert len(calls) == 2
    assert rows[0]["setup_error"].startswith("TimeoutExpired: Command '['npm', 'ci']' timed out")
