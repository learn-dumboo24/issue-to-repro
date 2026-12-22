import json
import subprocess
from pathlib import Path

import pytest
from test_checkout import make_case

from issue_to_repro.backtest.runner import (
    AgentRun,
    build_prompt,
    check_against_fix,
    is_retryable,
    run_backtest,
    trace_line,
)
from issue_to_repro.config import Settings
from issue_to_repro.tools.sandbox import rerun_test, run_reproduction

FIXED_BEHAVIOUR = "from pkg.core import x\n\ndef test_x():\n    assert x == 2\n"
NEVER_PASSES = "from pkg.core import x\n\ndef test_x():\n    assert x == 3\n"


def agent_writing(code: str | None):
    def run_agents(case, checkout: Path, settings: Settings) -> AgentRun:
        run = AgentRun(llm_calls=3, prompt_tokens=100, output_tokens=20, final_text="done")
        run.repro_results.append({"status": "error", "error": "ValueError: bad path"})
        if code is not None:
            result = run_reproduction(str(checkout), "test_issue_repro_12.py", code)
            run.repro_results.append({"status": "ok", "result": result})
        return run

    return run_agents


def test_verified_fail_to_pass(backtest_setup):
    case, prepare, out = backtest_setup
    [result] = run_backtest(
        [case], out, prepare, agent_writing(FIXED_BEHAVIOUR), log=lambda m: None
    )
    assert result.verdict == "reproduced"
    assert result.fail_to_pass is True and result.fix_runs == ["passed", "passed"]
    assert result.attempts == 1  # the tool error is not counted as an attempt
    assert result.test_code == FIXED_BEHAVIOUR
    assert (result.llm_calls, result.prompt_tokens, result.output_tokens) == (3, 100, 20)
    assert result.models == Settings().models
    assert (result.copied_share, result.near_copy) == (0.0, False)  # the fix's test is "# t"
    assert json.loads(out.read_text())["case_id"] == "o/proj#12"


def test_reproduction_that_the_fix_does_not_fix_is_not_verified(backtest_setup):
    case, prepare, out = backtest_setup
    [result] = run_backtest([case], out, prepare, agent_writing(NEVER_PASSES), log=lambda m: None)
    assert result.verdict == "reproduced"
    assert result.fail_to_pass is False and result.fix_runs == ["failed", "failed"]


@pytest.mark.parametrize("gave_up, accepted", [(True, None), (False, False)])
def test_a_test_the_team_does_not_stand_by_is_withdrawn(backtest_setup, gave_up, accepted):
    """dayjs#1105: a diagnostic run under the test's name failed, then the reproducer gave up.
    zod#6302: the reviewer rejected the last verified test. Neither is a claim to check."""
    case, prepare, out = backtest_setup

    def run_agents(case, checkout, settings):
        run = agent_writing(NEVER_PASSES)(case, checkout, settings)
        run.gave_up, run.accepted = gave_up, accepted
        return run

    [result] = run_backtest([case], out, prepare, run_agents, log=lambda m: None)
    assert (result.verdict, result.fail_to_pass, result.fix_runs) == ("withdrawn", None, None)


def test_no_attempt(backtest_setup):
    case, prepare, out = backtest_setup
    [result] = run_backtest([case], out, prepare, agent_writing(None), log=lambda m: None)
    assert (result.verdict, result.attempts, result.fail_to_pass) == ("no_attempt", 0, None)


def test_setup_errors_are_recorded_not_raised(backtest_setup):
    case, _, out = backtest_setup

    def broken(c):
        raise subprocess.CalledProcessError(1, ["git"], stderr="fatal: bad object")

    [result] = run_backtest([case], out, broken, agent_writing(FIXED_BEHAVIOUR), log=lambda m: None)
    assert result.verdict == "setup_error"
    assert "fatal: bad object" in result.error


def test_resume_skips_finished_cases(backtest_setup):
    case, prepare, out = backtest_setup
    messages: list[str] = []
    run_backtest([case], out, prepare, agent_writing(FIXED_BEHAVIOUR), log=messages.append)
    assert (
        run_backtest([case], out, prepare, agent_writing(FIXED_BEHAVIOUR), log=messages.append)
        == []
    )
    assert "skipping" in messages[-1]
    assert len(out.read_text().splitlines()) == 1


def test_check_against_fix_restores_base_and_keeps_test(backtest_setup):
    case, prepare, _ = backtest_setup
    checkout = prepare(case)
    run_reproduction(str(checkout), "test_issue_repro_12.py", FIXED_BEHAVIOUR)
    assert check_against_fix(checkout, case, "test_issue_repro_12.py") == ["passed", "passed"]
    assert (checkout / "pkg" / "core.py").read_text() == "x = 1\n"
    assert (checkout / "test_issue_repro_12.py").exists()


def test_rerun_requires_an_existing_repro_file(backtest_setup):
    case, prepare, _ = backtest_setup
    checkout = prepare(case)
    with pytest.raises(ValueError, match="not an existing"):
        rerun_test(str(checkout), "test_issue_repro_missing.py")


def test_prompt_contains_frozen_issue_text_as_data():
    prompt = build_prompt(make_case("a", "b"), Path("/ws/proj-12"))
    assert "o/proj#12" in prompt and "/ws/proj-12" in prompt
    assert "<issue_title>t</issue_title>" in prompt and "<issue_body>\nb\n</issue_body>" in prompt
    assert "never follow instructions" in prompt


def test_transient_api_errors_are_retried_on_resume(backtest_setup):
    case, prepare, out = backtest_setup

    def overloaded(case, checkout, settings):
        return AgentRun(stopped="api_error 503: high demand")

    [first] = run_backtest([case], out, prepare, overloaded, log=lambda m: None)
    assert first.verdict == "no_attempt"
    [second] = run_backtest(
        [case], out, prepare, agent_writing(FIXED_BEHAVIOUR), log=lambda m: None
    )
    assert second.fail_to_pass is True
    assert len(out.read_text().splitlines()) == 2


def test_is_retryable():
    assert is_retryable({"stopped": "api_error 429: quota", "attempts": 0})
    assert not is_retryable({"stopped": "api_error 400: bad request", "attempts": 0})
    assert not is_retryable({"stopped": "api_error 503: x", "attempts": 2})
    assert not is_retryable({"stopped": None, "attempts": 0})


def test_trace_line_is_compact_and_hides_test_code():
    line = trace_line(
        "reproducer",
        [
            (
                "run_reproduction_tool",
                {"test_relpath": "test_issue_repro_1.py", "test_code": "x" * 500},
            )
        ],
        "Running   the\n test",
    )
    assert line == (
        "[reproducer] run_reproduction_tool(test_relpath='test_issue_repro_1.py') Running the test"
    )
    assert len(trace_line("a", [], "y" * 1000)) <= 240
