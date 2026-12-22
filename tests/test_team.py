"""The agent team, driven by a scripted fake of the Messages API. Tools run for real (the sandbox
runs pytest on the tiny buggy repo from conftest), so the verdicts are real verdicts."""

import json
from types import SimpleNamespace
from typing import Any

import anthropic
import httpx
import pytest

from issue_to_repro import agents
from issue_to_repro.config import Settings
from issue_to_repro.team import (
    FALLBACK_BETA,
    MAX_TOOL_RESULT_CHARS,
    Team,
    add_user,
    final_result,
    run_team,
    tool_result,
)

GOOD_TEST = "from demo import add\n\n\ndef test_add():\n    assert add(2, 3) == 5\n"
PASSING_TEST = "from demo import add\n\n\ndef test_add():\n    assert add(3, 0) == 3\n"
BUG = {
    "label": "bug",
    "evidence": "add() subtracts",
    "summary": "add(2, 3) returns -1, expected 5",
    "locations": ["demo/__init__.py:1-2"],
    "missing": "",
}


def text(t: str) -> SimpleNamespace:
    return SimpleNamespace(type="text", text=t)


_ids = iter(range(10_000))


def use(name: str, **args: Any) -> SimpleNamespace:
    return SimpleNamespace(type="tool_use", id=f"toolu_{next(_ids)}", name=name, input=args)


def reply(*blocks: SimpleNamespace, stop: str | None = None, tokens: int = 100) -> Any:
    calls = any(b.type == "tool_use" for b in blocks)
    usage = SimpleNamespace(
        input_tokens=tokens,
        output_tokens=tokens // 10,
        cache_creation_input_tokens=0,
        cache_read_input_tokens=0,
    )
    return SimpleNamespace(
        content=list(blocks), stop_reason=stop or ("tool_use" if calls else "end_turn"), usage=usage
    )


def filed(headline: str, **fields: Any) -> Any:
    """The reporter's submit_report call."""
    report = {
        "outcome": "not_reproduced",
        "headline": headline,
        "locations": ["demo/__init__.py:1-2"],
        "tried": "",
        "missing": ["none"],
        "questions": [],
    }
    return reply(use("submit_report", **{**report, **fields}))


AGENT_BY_SYSTEM = {
    agents.TRIAGER_SYSTEM: "triager",
    agents.REPRODUCER_SYSTEM: "reproducer",
    agents.REVIEWER_SYSTEM: "reviewer",
    agents.REPORTER_SYSTEM: "reporter",
}


class Script:
    """Answers each agent's calls from its own queue; records every request."""

    def __init__(self, **queues: list[Any]) -> None:
        self.queues = {name: list(q) for name, q in queues.items()}
        self.requests: list[tuple[str, dict[str, Any]]] = []

    def create(self, **kwargs: Any) -> Any:
        agent = AGENT_BY_SYSTEM[kwargs["system"]]
        self.requests.append((agent, json.loads(json.dumps(kwargs, default=repr))))
        queue = self.queues.get(agent) or []
        if not queue:
            raise AssertionError(f"unexpected call to {agent}")
        item = queue.pop(0)
        if isinstance(item, Exception):
            raise item
        return item(kwargs) if callable(item) else item

    def calls(self, agent: str) -> list[dict[str, Any]]:
        return [kw for name, kw in self.requests if name == agent]


@pytest.fixture
def settings(workspace) -> Settings:
    return Settings(max_repro_attempts=3)


def prompt(repo) -> str:
    return f"Reproduce issue o/demo#7. The repository is checked out at {repo}.\nadd() subtracts."


def run_repro(repo, code: str) -> SimpleNamespace:
    return use("run_reproduction", repo_dir=str(repo), test_relpath="test_issue_repro_7.py",
               test_code=code)  # fmt: skip


def test_the_reproducer_starts_with_what_the_triager_read(workspace, settings):
    script = Script(
        triager=[
            reply(use("read_file", repo_dir=str(workspace), path="demo/__init__.py")),
            reply(use("report_triage", **BUG)),
        ],
        reproducer=[reply(run_repro(workspace, GOOD_TEST)), reply(text("Reproduced."))],
        reviewer=[reply(use("submit_review", accept=True, reason="matches", fix=""))],
        reporter=[filed("Verified reproduction: test_issue_repro_7.py")],
    )
    run_team(prompt(workspace), settings, script)
    first = script.calls("reproducer")[0]["messages"][0]["content"]
    assert "Code the triager already read" in first
    assert '### read_file {"path": "demo/__init__.py"}' in first and "def add" in first


def test_verified_reproduction_end_to_end(workspace, settings):
    script = Script(
        triager=[
            reply(use("find_code", repo_dir=str(workspace), query="add numbers")),
            reply(text("Found it."), use("report_triage", **BUG)),
        ],
        reproducer=[reply(run_repro(workspace, GOOD_TEST)), reply(text("Reproduced."))],
        reviewer=[reply(use("submit_review", accept=True, reason="matches", fix=""))],
        reporter=[filed("Verified reproduction: test_issue_repro_7.py")],
    )
    run = run_team(prompt(workspace), settings, script)
    assert run.stopped is None
    assert run.triage == BUG
    assert run.accepted is True
    # The heading and the test come from the pipeline, not from the reporter's words.
    assert run.final_text.startswith("**REPRODUCED:** Verified reproduction")
    assert "def test_add():" in run.final_text and "python -m pytest" in run.final_text
    # It also comes marked as a strict xfail, run in the sandbox, ready to commit today.
    assert "Commit it now, marked as an expected failure" in run.final_text
    assert "@pytest.mark.xfail(strict=True" in run.final_text
    assert (workspace / "test_issue_repro_7.py").read_text() == GOOD_TEST  # the plain one is back
    assert run.report is not None and run.report["headline"].startswith("Verified")
    [attempt] = run.repro_results
    assert attempt["result"]["verdict"] == "reproduced"
    assert run.llm_calls == 6 and run.prompt_tokens == 600 and run.output_tokens == 60
    # Haiku: triager x2 and reporter; Opus: reproducer x2 and reviewer. Each 100 in, 10 out.
    expected = 3 * (100 * 2.0 + 10 * 10.0) / 1e6 + 3 * (100 * 4.0 + 10 * 20.0) / 1e6
    assert run.cost_usd == pytest.approx(expected)
    # The reporter is told what the sandbox and reviewer decided, not what a model claimed.
    facts = script.calls("reporter")[0]["messages"][0]["content"]
    assert '"verified": true' in facts and GOOD_TEST.splitlines()[0] in facts
    # The triager's find_code call really ran and found add().
    assert any("find_code" in line for line in run.trace)


def test_requests_use_effort_caching_and_fallbacks_where_supported(workspace, settings):
    script = Script(
        triager=[reply(use("report_triage", **{**BUG, "label": "question"}))],
        reporter=[filed("A question, not a bug.")],
    )
    run_team(prompt(workspace), settings, script)
    triage = script.calls("triager")[0]
    assert triage["model"] == "claude-sonnet-5-6"
    assert triage["output_config"] == {"effort": "low"}
    assert triage["cache_control"] == {"type": "ephemeral"}
    assert triage["fallbacks"] == "default"  # Sonnet 5.6 has a server-side fallback
    names = [t["name"] for t in triage["tools"]]
    assert names == ["find_code", "search_code", "read_file", "report_triage"]
    assert all(t["input_schema"]["additionalProperties"] is False for t in triage["tools"])
    # Opus requests carry the refusal fallback.
    team = Team(settings, Script(reviewer=[reply(text("ok"))]))
    team.call("reviewer", "claude-opus-5-5", "high", agents.REVIEWER_SYSTEM, [], [])
    [request] = team.client.calls("reviewer")
    assert request["fallbacks"] == "default" and request["betas"] == [FALLBACK_BETA]
    # Haiku has none.
    team = Team(settings, Script(triager=[reply(text("ok"))]))
    team.call("triager", "claude-haiku-5-5", "low", agents.TRIAGER_SYSTEM, [], [])
    [request] = team.client.calls("triager")
    assert "fallbacks" not in request


def test_non_bugs_get_no_reproduction(workspace, settings):
    script = Script(
        triager=[reply(use("report_triage", **{**BUG, "label": "feature_request"}))],
        reporter=[filed("Feature request.")],
    )
    run = run_team(prompt(workspace), settings, script)
    assert run.repro_results == [] and run.accepted is None
    assert script.calls("reproducer") == []


def test_triager_is_nudged_once_then_the_run_stops(workspace, settings):
    script = Script(
        triager=[reply(text("I think it is a bug.")), reply(text("Still thinking."))],
        reporter=[filed("Could not triage.")],
    )
    run = run_team(prompt(workspace), settings, script)
    assert run.stopped == "triage_missing"
    nudge = script.calls("triager")[1]
    assert nudge["messages"][-1]["content"][-1]["text"] == "Call report_triage now."
    assert "tools" in nudge and [t["name"] for t in nudge["tools"]] == ["report_triage"]


def test_unverified_tests_never_reach_the_reviewer(workspace, settings):
    script = Script(
        triager=[reply(use("report_triage", **BUG))],
        reproducer=[
            reply(run_repro(workspace, PASSING_TEST)),
            reply(text("Done.")),
            reply(run_repro(workspace, GOOD_TEST)),
            reply(text("Done now.")),
        ],
        reviewer=[reply(use("submit_review", accept=True, reason="ok", fix=""))],
        reporter=[filed("report")],
    )
    run = run_team(prompt(workspace), settings, script)
    verdicts = [r["result"]["verdict"] for r in run.repro_results]
    assert verdicts == ["not_reproduced", "reproduced"]
    assert len(script.calls("reviewer")) == 1
    second_round = script.calls("reproducer")[2]["messages"][-1]["content"][-1]["text"]
    assert "verdict for your last test was not_reproduced" in second_round


def test_reviewer_rejection_sends_the_fix_back(workspace, settings):
    script = Script(
        triager=[reply(use("report_triage", **BUG))],
        reproducer=[
            reply(run_repro(workspace, GOOD_TEST)),
            reply(text("Done.")),
            reply(run_repro(workspace, GOOD_TEST)),
            reply(text("Fixed.")),
        ],
        reviewer=[
            reply(use("submit_review", accept=False, reason="asserts a guess", fix="use 2 and 3")),
            reply(use("submit_review", accept=True, reason="ok", fix="", tighten="pick one")),
        ],
        reporter=[filed("report")],
    )
    run = run_team(prompt(workspace), settings, script)
    assert run.accepted is True and run.tighten == "pick one"
    assert "**Once you choose a fix:** pick one" in run.final_text
    feedback = script.calls("reproducer")[2]["messages"][-1]["content"][-1]["text"]
    assert "rejected the test: asserts a guess" in feedback and "use 2 and 3" in feedback
    # The reviewer starts fresh each time: no reproducer history in its context.
    first_review = script.calls("reviewer")[0]["messages"]
    assert len(first_review) == 1 and GOOD_TEST.splitlines()[-1] in first_review[0]["content"]
    assert "Earlier rounds" not in first_review[0]["content"]
    # The second reviewer sees what the first asked for (jotai#568).
    tools = [tool["name"] for tool in script.calls("reviewer")[0]["tools"]]
    assert "try_fix" in tools and "read_file" in tools
    second = script.calls("reviewer")[1]["messages"][0]["content"]
    assert "Round 1: asserts a guess" in second and "Fix asked for: use 2 and 3" in second


def test_reproducer_can_give_up(workspace, settings):
    script = Script(
        triager=[reply(use("report_triage", **BUG))],
        reproducer=[reply(use("give_up", reason="Windows only", missing="a Windows runner"))],
        reporter=[filed("Not reproducible here.")],
    )
    run = run_team(prompt(workspace), settings, script)
    assert run.repro_results == []
    facts = script.calls("reporter")[0]["messages"][0]["content"]
    assert "Windows only" in facts


def test_rounds_are_capped(workspace, settings):
    no_test = reply(text("I could not write one."))
    script = Script(
        triager=[reply(use("report_triage", **BUG))],
        reproducer=[no_test, no_test, no_test],
        reporter=[filed("report", outcome="reproduced")],
    )
    run = run_team(prompt(workspace), settings, script)
    assert len(script.calls("reproducer")) == 3  # max_repro_attempts
    # A model that calls an unverified test "reproduced" cannot change the heading.
    assert run.final_text.startswith("**NOT REPRODUCED:** report")
    nudge = script.calls("reproducer")[1]["messages"][-1]["content"][-1]["text"]
    assert nudge.startswith("You did not run a test")


def test_tool_budget_returns_an_error_instead_of_running(workspace):
    settings = Settings(triager_max_tool_calls=1)
    search = use("search_code", repo_dir=str(workspace), query="add")
    script = Script(
        triager=[
            reply(search, use("search_code", repo_dir=str(workspace), query="sub")),
            reply(use("report_triage", **BUG)),
        ]
    )
    team = Team(settings, script)
    messages: list[dict[str, Any]] = [{"role": "user", "content": "go"}]
    team.loop(
        "triager", "claude-haiku-5-5", "low", agents.TRIAGER_SYSTEM, ["search_code"],
        messages, 1, agents.REPORT_TRIAGE,
    )  # fmt: skip
    results = messages[2]["content"]
    assert '"status": "ok"' in results[0]["content"]
    assert results[1]["is_error"] is True and "budget of 1" in results[1]["content"]


def test_call_and_token_budgets_stop_the_run(workspace):
    endless = [reply(use("search_code", repo_dir=str(workspace), query="add"))] * 10
    run = run_team(prompt(workspace), Settings(backtest_max_llm_calls=3), Script(triager=endless))
    assert run.stopped == "llm_call_limit" and run.llm_calls == 3

    big = [reply(use("search_code", repo_dir=str(workspace), query="add"), tokens=300)] * 10
    run = run_team(prompt(workspace), Settings(backtest_max_tokens=500), Script(triager=big))
    assert run.stopped == "token_budget" and run.llm_calls == 2


def test_refusals_and_api_errors_are_recorded(workspace, settings):
    script = Script(triager=[reply(text(""), stop="refusal")])
    assert run_team(prompt(workspace), settings, script).stopped == "refusal (triager)"

    request = httpx.Request("POST", "https://api.anthropic.com/v1/messages")
    overloaded = anthropic.APIStatusError(
        "overloaded", response=httpx.Response(529, request=request), body=None
    )
    run = run_team(prompt(workspace), settings, Script(triager=[overloaded]))
    assert run.stopped.startswith("api_error 529")

    with pytest.raises(RuntimeError):
        run_team(prompt(workspace), settings, Script(triager=[RuntimeError("bug in our code")]))


def test_unknown_models_leave_the_run_unpriced(workspace):
    settings = Settings(triager_model="claude-future-9")
    script = Script(
        triager=[reply(use("report_triage", **{**BUG, "label": "duplicate"}))],
        reporter=[filed("dup")],
    )
    run = run_team(prompt(workspace), settings, script)
    assert run.cost_unpriced is True


def test_reviewer_that_never_submits_leaves_the_test_unaccepted(workspace, settings):
    script = Script(
        triager=[reply(use("report_triage", **BUG))],
        reproducer=[reply(run_repro(workspace, GOOD_TEST)), reply(text("Done."))],
        reviewer=[reply(text("Looks fine")), reply(text("Really fine"))],
        reporter=[filed("report")],
    )
    run = run_team(prompt(workspace), settings, script)
    assert run.accepted is None
    assert final_result(run)["verified"] is False


def test_helpers():
    long = tool_result("t1", {"status": "ok", "result": "x" * (MAX_TOOL_RESULT_CHARS + 10)})
    assert long["content"].endswith("[truncated]") and "is_error" not in long
    messages: list[dict[str, Any]] = [{"role": "user", "content": "start"}]
    add_user(messages, [{"type": "text", "text": "more"}])
    assert messages == [
        {"role": "user", "content": [{"type": "text", "text": "start"}, {"type": "text", "text": "more"}]}
    ]  # fmt: skip
    assert final_result(SimpleNamespace(repro_results=[], accepted=None)) == {
        "verified": False,
        "verdict": "no_attempt",
    }


def test_reporter_that_never_submits_leaves_no_report(workspace, settings):
    script = Script(
        triager=[reply(use("report_triage", **{**BUG, "label": "question"}))],
        reporter=[reply(text("A question.")), reply(text("Still a question."))],
    )
    run = run_team(prompt(workspace), settings, script)
    assert run.report is None and run.final_text == ""
    nudge = script.calls("reporter")[1]
    assert nudge["messages"][-1]["content"][-1]["text"] == "Call submit_report now."


def _sse(*events: dict) -> bytes:
    return b"".join(f"event: {e['type']}\ndata: {json.dumps(e)}\n\n".encode() for e in events)


def test_the_sdk_client_streams_so_a_long_request_is_allowed():
    """Live run 1 of /repro: with max_tokens at 32,000 the SDK refused a non-streaming call
    ("Streaming is required ..."), before sending anything. Calls now stream."""
    import httpx2
    from pydantic import SecretStr

    from issue_to_repro.team import anthropic_client

    seen: list[dict] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        body = json.loads(request.content)
        seen.append(body)
        message = {
            "id": "msg_1", "type": "message", "role": "assistant", "model": body["model"],
            "content": [], "stop_reason": None, "stop_sequence": None,
            "usage": {"input_tokens": 12, "output_tokens": 0},
        }  # fmt: skip
        stream = _sse(
            {"type": "message_start", "message": message},
            {"type": "content_block_start", "index": 0,
             "content_block": {"type": "text", "text": ""}},
            {"type": "content_block_delta", "index": 0,
             "delta": {"type": "text_delta", "text": "done"}},
            {"type": "content_block_stop", "index": 0},
            {"type": "message_delta", "delta": {"stop_reason": "end_turn", "stop_sequence": None},
             "usage": {"output_tokens": 3}},
            {"type": "message_stop"},
        )  # fmt: skip
        return httpx2.Response(200, content=stream, headers={"content-type": "text/event-stream"})

    settings = Settings(anthropic_api_key=SecretStr("sk-test"), model_retry_attempts=0)
    transport = httpx2.MockTransport(handler)
    client = anthropic_client(settings, http_client=httpx2.Client(transport=transport))
    team = Team(settings, client)
    response = team.call("reviewer", "claude-opus-5-6", "high", agents.REVIEWER_SYSTEM, [], [])
    assert response.content[0].text == "done" and response.stop_reason == "end_turn"
    assert seen[0]["stream"] is True and seen[0]["max_tokens"] == settings.anthropic_max_tokens
    assert seen[0]["fallbacks"] == "default"
    assert (team.run.prompt_tokens, team.run.output_tokens) == (12, 3)
    with pytest.raises(ValueError, match="ANTHROPIC_API_KEY"):
        anthropic_client(Settings(anthropic_api_key=None))


def test_usage_and_cost_are_exact_per_agent(workspace, settings):
    cached = reply(use("report_triage", **{**BUG, "label": "duplicate"}))
    cached.usage = SimpleNamespace(input_tokens=1_000, output_tokens=2_000,
                                   cache_creation_input_tokens=4_000,
                                   cache_read_input_tokens=50_000)  # fmt: skip
    fell_back = filed("dup")
    fell_back.model = "claude-opus-5-5"  # a fallback answered: priced as the model that answered
    script = Script(triager=[cached], reporter=[fell_back])
    run = run_team(prompt(workspace), settings, script)
    triager = run.usage["triager"]
    assert (triager["calls"], triager["cache_read_tokens"], triager["output_tokens"]) == (
        1,
        50_000,
        2_000,
    )
    # Sonnet 5.6: $2 in, $10 out; a cache write costs 1.25x, a cache read 0.1x.
    expected = (1_000 * 2 + 4_000 * 2 * 1.25 + 50_000 * 2 * 0.1 + 2_000 * 10) / 1e6
    assert triager["cost_usd"] == pytest.approx(expected)
    assert run.usage["reporter"]["cost_usd"] == pytest.approx((100 * 4 + 10 * 20) / 1e6)
    assert run.cost_usd == pytest.approx(expected + (100 * 4 + 10 * 20) / 1e6)
    assert triager["seconds"] >= 0
