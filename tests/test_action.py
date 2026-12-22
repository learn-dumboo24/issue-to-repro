import json

import pytest
from conftest import commit, git

from issue_to_repro import action
from issue_to_repro.backtest.runner import AgentRun
from issue_to_repro.cli import main
from issue_to_repro.config import Settings

FAILING = "from demo import add\n\ndef test_add():\n    assert add(2, 2) == 4\n"


def event(body="/repro", association="MEMBER", pull_request=False, number=7):
    issue = {"number": number, "title": "add() subtracts", "body": "add(2, 2) gives 0"}
    if pull_request:
        issue["pull_request"] = {"url": "x"}
    return {
        "repository": {"full_name": "o/r"},
        "issue": issue,
        "comment": {"body": body, "user": {"login": "maint"}, "author_association": association},
    }


@pytest.mark.parametrize(
    ("comment", "command"),
    [
        ("/repro", "run"),
        ("  /REPRO  \nplease", "run"),
        ("/repro   post", "post"),
        ("/repro post now", None),
        ("please /repro", None),
        ("", None),
    ],
)
def test_parse_command(comment, command):
    assert action.parse_command(comment) == command


def test_request_from_an_issue_comment():
    request = action.request_from_event(event())
    assert (request.repo, request.issue, request.command, request.actor) == (
        "o/r",
        7,
        "run",
        "maint",
    )
    assert request.from_maintainer
    assert not action.request_from_event(event(association="CONTRIBUTOR")).from_maintainer


def test_pull_requests_and_other_comments_are_not_requests():
    assert action.request_from_event(event(pull_request=True)) is None
    assert action.request_from_event(event(body="thanks!")) is None
    assert action.request_from_event({"repository": {"full_name": "o/r"}}) is None


@pytest.fixture
def checkout(workspace):
    git(workspace, "init", "-q")
    commit(workspace, "buggy", {})
    return workspace


def fake_run(code=FAILING, accepted=True, report="**REPRODUCED:** add subtracts."):
    def run(prompt, settings):
        agent_run = AgentRun(final_text=report, accepted=accepted, triage={"label": "bug"})
        agent_run.cost_usd = 0.4123
        agent_run.usage = {"reproducer": {"calls": 3, "input_tokens": 2000.0,
                                          "cache_write_tokens": 1000.0, "cache_read_tokens": 9000.0,
                                          "output_tokens": 4000.0, "seconds": 41.2,
                                          "cost_usd": 0.4123}}  # fmt: skip
        if code is not None:  # what run_reproduction returns for a test that fails every run
            result = {
                "verdict": "reproduced",
                "test_path": "test_issue_repro_7.py",
                "test_code": code,
            }
            agent_run.repro_results.append({"status": "ok", "result": result})
        return agent_run

    return run


def run_issue(checkout, **kwargs):
    installed = []
    request = action.request_from_event(event())
    result = action.run_issue(
        request, checkout, Settings(sandbox="docker"), installed.append, fake_run(**kwargs)
    )
    return result, installed


def test_run_issue_installs_and_records_a_verified_test(checkout):
    result, installed = run_issue(checkout)
    assert installed == [checkout]
    assert (result.verified, result.verdict, result.label) == (True, "reproduced", "bug")
    assert result.test_code == FAILING and result.commit == git(checkout, "rev-parse", "HEAD")


def test_a_test_the_reviewer_rejected_is_not_verified(checkout):
    result, _ = run_issue(checkout, accepted=False)
    assert (result.verified, result.verdict) == (False, "reproduced")


def test_run_issue_refuses_outside_the_docker_sandbox(checkout):
    request = action.request_from_event(event())
    with pytest.raises(RuntimeError, match="SANDBOX=docker"):
        action.run_issue(request, checkout, Settings(sandbox="local"), print, fake_run())


def test_summary_and_comment(checkout, tmp_path):
    result, _ = run_issue(checkout)
    path = action.write_result(result, tmp_path / "out")
    stored = action.load_result(path, "o/r", 7)
    summary = action.summary(stored)
    assert summary.startswith("## issue-to-repro on #7: a verified failing test")
    assert "**This run:** model cost $0.41, 0 min 0" in summary
    assert "| reproducer | 3 | 2,000 | 1,000 | 9,000 | 4,000 | 41 s | $0.412 |" in summary
    assert "This run" not in action.comment_body(stored, "maint")
    assert "Nothing has been posted." in summary
    body = action.comment_body(stored, "maint")
    assert body.startswith("**REPRODUCED:** add subtracts.")
    assert "Posted at the request of @maint." in body and result.commit[:12] in body


def test_a_result_for_another_issue_is_refused(checkout, tmp_path):
    result, _ = run_issue(checkout)
    path = action.write_result(result, tmp_path)
    with pytest.raises(ValueError, match="not o/r#8"):
        action.load_result(path, "o/r", 8)


def test_a_run_that_stopped_still_says_so():
    text = action.comment_text({"report": "", "stopped": "budget"})
    assert text == "**NOT REPRODUCED:** the agents stopped before writing a report (budget)."
    assert "no verified test" in action.summary({"issue": 3, "verified": False, "report": "x"})
    assert action.spend_line({"cost_usd": None, "seconds": 125.0}) == [
        "**This run:** 2 min 05 s.",
        "",
    ]


def test_cli_check_and_comment(checkout, tmp_path, capsys):
    event_path = tmp_path / "event.json"
    event_path.write_text(json.dumps(event()))
    main(["action", "check", "--event", str(event_path)])
    found = json.loads(capsys.readouterr().out)
    assert (found["command"], found["issue"], found["maintainer"]) == ("run", 7, True)

    result, _ = run_issue(checkout)
    path = action.write_result(result, tmp_path / "out")
    event_path.write_text(json.dumps(event(body="/repro post")))
    main(["action", "comment", "--result", str(path), "--event", str(event_path)])
    assert "Posted at the request of @maint." in capsys.readouterr().out

    event_path.write_text(json.dumps(event(body="lgtm")))
    main(["action", "check", "--event", str(event_path)])
    assert json.loads(capsys.readouterr().out) == {}
    with pytest.raises(SystemExit, match="not a /repro comment"):
        main(["action", "comment", "--result", str(path), "--event", str(event_path)])


def test_cli_run_writes_the_result_and_summary(checkout, tmp_path, monkeypatch, capsys):
    import issue_to_repro.backtest.checkout as checkout_module
    import issue_to_repro.backtest.runner as runner_module

    monkeypatch.setenv("SANDBOX", "docker")
    monkeypatch.setattr(checkout_module, "install_env", lambda target, python: None)
    monkeypatch.setattr(checkout_module, "standalone_python", lambda: "3.12")
    monkeypatch.setattr(runner_module, "run_prompt_team", fake_run())
    event_path = tmp_path / "event.json"
    event_path.write_text(json.dumps(event()))
    out = tmp_path / "out"
    main(
        [
            "action",
            "run",
            "--event",
            str(event_path),
            "--checkout",
            str(checkout),
            "--out",
            str(out),
        ]
    )
    assert json.loads((out / "result.json").read_text())["verified"] is True
    assert (out / "summary.md").read_text().startswith("## issue-to-repro on #7")
    assert "a verified failing test" in capsys.readouterr().out


def test_no_workflow_job_holds_both_the_key_and_a_write_token():
    yaml = pytest.importorskip("yaml")
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    workflow = yaml.safe_load((root / ".github/workflows/repro.yml").read_text())
    assert workflow["permissions"] == {}
    with_key = []
    for name, job in workflow["jobs"].items():
        holds_key = "secrets.ANTHROPIC_API_KEY" in json.dumps(job)
        writes = "write" in (job.get("permissions") or {}).values()
        assert not (holds_key and writes), name
        if holds_key:
            with_key.append(name)
    assert with_key == ["reproduce"]
    example = (root / "examples/issue-to-repro.yml").read_text()
    assert "learn-dumboo24/issue-to-repro/.github/workflows/repro.yml@" in example
