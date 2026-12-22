"""Run the agent team (agents.py) on one issue: triager, reproducer <-> reviewer, reporter.

Each agent is a manual tool-use loop on the Claude Messages API, so every model call and tool call
passes through code that counts it, caps it, traces it and records it. The whole run shares one
budget of model calls and tokens; when it is spent the run stops and says so.
"""

import json
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

from . import agents, report
from .backtest.pricing import PRICES, call_cost_usd
from .backtest.runner import AgentRun, trace_line
from .config import Settings
from .observability.tracing import TRACER
from .tools import TOOL_SCHEMAS, call_tool

# Models that accept the server-side refusal fallback; on a policy decline the API re-runs the
# request on a fallback model it chooses, inside the same call.
FALLBACK_MODELS = {
    "claude-opus-5-6",
    "claude-sonnet-5-6",
    "claude-opus-5-5",
    "claude-sonnet-5-5",
    "claude-fable-5-2",
}
FALLBACK_BETA = "server-side-fallback-2026-07-01"
MAX_TOOL_RESULT_CHARS = 12_000
MAX_EXTRA_MODEL_CALLS = 3  # per agent loop, beyond its tool-call cap, before it is cut off


class ModelClient(Protocol):
    """The one call the team needs: `client.beta.messages.create` of the Anthropic SDK."""

    def create(self, **kwargs: Any) -> Any: ...


class StopRun(Exception):
    """The run cannot go on: budget spent, a refusal, or an API error. `reason` is recorded."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


@dataclass
class LoopResult:
    terminal: dict[str, Any] | None  # input of the terminal tool, if the agent called it
    text: str  # the agent's last text


def anthropic_client(settings: Settings, http_client: Any = None) -> ModelClient:
    """The official SDK client. The base URL and key are explicit: the SDK would otherwise read
    ANTHROPIC_BASE_URL, which some sandboxes set for their own use."""
    from anthropic import Anthropic

    key = settings.anthropic_api_key
    if key is None:
        raise ValueError("the agent team needs ANTHROPIC_API_KEY (in the environment or .env)")
    client = Anthropic(
        api_key=key.get_secret_value(),
        base_url=settings.claude_api_base_url,
        max_retries=settings.model_retry_attempts,
        http_client=http_client,
    )
    return _SdkClient(client)


USAGE_KEYS = (
    "calls",
    "input_tokens",
    "cache_write_tokens",
    "cache_read_tokens",
    "output_tokens",
    "seconds",
    "cost_usd",
)


class _SdkClient:
    """Streams every request: with thinking and a high `max_tokens`, the SDK refuses a
    non-streaming call that could run past its ten-minute limit. The final message is returned
    whole, as `create` would."""

    def __init__(self, client: Any) -> None:
        self._messages = client.beta.messages

    def create(self, **kwargs: Any) -> Any:
        with self._messages.stream(**kwargs) as stream:
            return stream.get_final_message()


def api_error_reason(exc: Exception) -> str | None:
    """`api_error <status>: <message>` for Anthropic SDK errors, None for anything else."""
    import anthropic

    if isinstance(exc, anthropic.APIStatusError):
        return f"api_error {exc.status_code}: {exc.message}"[:300]
    if isinstance(exc, anthropic.APIConnectionError):
        return f"api_error connection: {exc}"[:300]
    return None


class Team:
    def __init__(self, settings: Settings, client: ModelClient) -> None:
        self.settings = settings
        self.client = client
        self.run = AgentRun()
        # What the triager searched and read, handed to the reproducer (agents.code_already_read).
        self.triage_reads: list[tuple[str, dict[str, Any], str]] = []
        # Rejected rounds, shown to later reviewers (agents.earlier_reviews).
        self.rejected: list[dict[str, Any]] = []

    # --- one model call -------------------------------------------------------------------
    def call(
        self,
        agent: str,
        model: str,
        effort: str,
        system: str,
        tools: list[dict[str, Any]],
        messages: list[dict[str, Any]],
    ) -> Any:
        s, run = self.settings, self.run
        if run.llm_calls >= s.backtest_max_llm_calls:
            raise StopRun("llm_call_limit")
        if run.prompt_tokens + run.output_tokens > s.backtest_max_tokens:
            raise StopRun("token_budget")
        kwargs: dict[str, Any] = {
            "model": model,
            "max_tokens": s.anthropic_max_tokens,
            "system": system,
            "messages": messages,
            "output_config": {"effort": effort},
            "cache_control": {"type": "ephemeral"},
        }
        if tools:
            kwargs["tools"] = tools
        if model in FALLBACK_MODELS:
            kwargs["betas"] = [FALLBACK_BETA]
            kwargs["fallbacks"] = "default"
        with TRACER.start_as_current_span(
            f"generate_content {model}",
            attributes={
                "gen_ai.operation.name": "generate_content",
                "gen_ai.agent.name": agent,
                "gen_ai.request.model": model,
            },
        ) as span:
            started = time.monotonic()
            response = self.client.create(**kwargs)
            seconds = time.monotonic() - started
            usage = response.usage
            uncached = usage.input_tokens or 0
            written = getattr(usage, "cache_creation_input_tokens", 0) or 0
            read = getattr(usage, "cache_read_input_tokens", 0) or 0
            prompt = uncached + written + read
            output = usage.output_tokens or 0
            span.set_attribute("gen_ai.usage.input_tokens", prompt)
            span.set_attribute("gen_ai.usage.output_tokens", output)
            span.set_attribute("gen_ai.response.stop_reason", str(response.stop_reason))
        run.llm_calls += 1
        run.prompt_tokens += prompt
        run.output_tokens += output
        # A fallback may answer with another model: price the one that answered.
        answered = getattr(response, "model", None)
        priced = answered if isinstance(answered, str) and answered in PRICES else model
        try:
            cost = call_cost_usd(priced, uncached, written, read, output)
        except ValueError:
            run.cost_unpriced = True
            cost = 0.0
        else:
            run.cost_usd = (run.cost_usd or 0.0) + cost
        row = run.usage.setdefault(agent, dict.fromkeys(USAGE_KEYS, 0.0))
        for key, value in zip(
            USAGE_KEYS, (1, uncached, written, read, output, seconds, cost), strict=True
        ):
            row[key] += value
        if response.stop_reason == "refusal":
            raise StopRun(f"refusal ({agent})")
        return response

    # --- one agent's tool loop ------------------------------------------------------------
    def loop(
        self,
        agent: str,
        model: str,
        effort: str,
        system: str,
        tool_names: list[str],
        messages: list[dict[str, Any]],
        max_tool_calls: int,
        terminal: dict[str, Any] | None = None,
    ) -> LoopResult:
        """Run `agent` until it ends its turn or calls `terminal`. Appends to `messages`."""
        tools = [TOOL_SCHEMAS[name] for name in tool_names]
        if terminal is not None:
            tools.append(terminal)
        used = 0
        text = ""
        for _ in range(max_tool_calls + MAX_EXTRA_MODEL_CALLS):
            response = self.call(agent, model, effort, system, tools, messages)
            messages.append({"role": "assistant", "content": response.content})
            text = "".join(b.text for b in response.content if b.type == "text").strip() or text
            calls = [b for b in response.content if b.type == "tool_use"]
            self.run.trace.append(trace_line(agent, [(c.name, dict(c.input)) for c in calls], text))
            if not calls:
                return LoopResult(None, text)
            results: list[dict[str, Any]] = []
            finished: dict[str, Any] | None = None
            for call in calls:
                if terminal is not None and call.name == terminal["name"]:
                    finished = dict(call.input)
                    result: dict[str, Any] = {"status": "ok", "result": "recorded"}
                elif used >= max_tool_calls:
                    result = {
                        "status": "error",
                        "error": f"Tool budget of {max_tool_calls} calls is used up. Stop calling "
                        "tools and finish with what you have.",
                    }
                else:
                    used += 1
                    result = self.tool(agent, call.name, dict(call.input))
                results.append(tool_result(call.id, result))
            add_user(messages, results)
            if finished is not None:
                return LoopResult(finished, text)
        return LoopResult(None, text)

    def tool(self, agent: str, name: str, args: dict[str, Any]) -> dict[str, Any]:
        with TRACER.start_as_current_span(
            f"execute_tool {name}",
            attributes={
                "gen_ai.operation.name": "execute_tool",
                "gen_ai.agent.name": agent,
                "gen_ai.tool.name": name,
            },
        ):
            result = call_tool(name, args)
        if agent == "triager" and result.get("status") == "ok":
            self.triage_reads.append((name, args, result_text(result)))
        if name == "run_reproduction":
            if result.get("status") == "ok":
                result["result"]["test_code"] = args.get("test_code", "")
                result["result"]["repo_dir"] = args.get("repo_dir", "")
            self.run.repro_results.append(result)
        return result

    # --- the pipeline -----------------------------------------------------------------------
    def triage(self, prompt: str) -> dict[str, Any] | None:
        s = self.settings
        messages: list[dict[str, Any]] = [{"role": "user", "content": prompt}]
        with agent_span("triager"):
            for nudge in (False, True):
                if nudge:
                    add_user(messages, [text_block("Call report_triage now.")])
                result = self.loop(
                    "triager",
                    s.triager_model,
                    s.triager_effort,
                    agents.TRIAGER_SYSTEM,
                    agents.TRIAGER_TOOLS if not nudge else [],
                    messages,
                    s.triager_max_tool_calls,
                    agents.REPORT_TRIAGE,
                )
                if result.terminal is not None:
                    return result.terminal
        return None

    def reproduce(self, prompt: str, triage: dict[str, Any]) -> dict[str, Any]:
        """Reproducer <-> reviewer rounds. Returns what happened, for the reporter."""
        s = self.settings
        messages: list[dict[str, Any]] = [
            {
                "role": "user",
                "content": f"{prompt}\n\nTriage notes (from a colleague; check them yourself):\n"
                + json.dumps(triage, indent=1)
                + agents.code_already_read(self.triage_reads),
            }
        ]
        outcome: dict[str, Any] = {"rounds": 0, "gave_up": None, "review": None}
        for _ in range(s.max_repro_attempts):
            outcome["rounds"] += 1
            before = len(self.run.repro_results)
            with agent_span("reproducer"):
                result = self.loop(
                    "reproducer",
                    s.reproducer_model,
                    s.reproducer_effort,
                    agents.REPRODUCER_SYSTEM,
                    agents.REPRODUCER_TOOLS,
                    messages,
                    s.reproducer_max_tool_calls,
                    agents.GIVE_UP,
                )
            if result.terminal is not None:
                outcome["gave_up"] = result.terminal
                self.run.gave_up = True
                return outcome
            attempts = self.run.repro_results[before:]
            last = attempts[-1] if attempts else None
            if last is None:
                feedback = "You did not run a test. Run one with run_reproduction, or call give_up."
            elif last.get("status") != "ok" or last["result"]["verdict"] != "reproduced":
                verdict = last.get("result", {}).get("verdict") or last.get("error", "error")
                feedback = (
                    f"The sandbox verdict for your last test was {verdict}. Fix it and run it "
                    "again, or call give_up if the bug cannot be reproduced here."
                )
            else:
                review = self.review(prompt, last["result"])
                outcome["review"] = review
                if review is None:
                    self.run.accepted = None
                    return outcome
                self.run.accepted = bool(review["accept"])
                if self.run.accepted:
                    self.run.tighten = str(review.get("tighten") or "")
                    return outcome
                self.rejected.append({"test_code": last["result"].get("test_code", ""), **review})
                feedback = (
                    f"The reviewer rejected the test: {review['reason']}\nFix: {review['fix']}"
                )
            add_user(messages, [text_block(feedback)])
        return outcome

    def review(self, prompt: str, attempt: dict[str, Any]) -> dict[str, Any] | None:
        s = self.settings
        content = (
            f"{prompt}\n\nCandidate test ({attempt['test_path']}):\n"
            f"```{report.code_language(attempt['test_path'])}\n{attempt.get('test_code', '')}\n```\n\n"
            f"Sandbox verdict: {attempt['verdict']} (runs: {', '.join(attempt['runs'])}).\n"
            f"Output of the last run:\n```\n{attempt.get('last_output_tail', '')}\n```"
            + agents.earlier_reviews(self.rejected)
        )
        messages: list[dict[str, Any]] = [{"role": "user", "content": content}]
        with agent_span("reviewer"):
            for nudge in (False, True):
                if nudge:
                    add_user(messages, [text_block("Call submit_review now.")])
                result = self.loop(
                    "reviewer",
                    s.reviewer_model,
                    s.reviewer_effort,
                    agents.REVIEWER_SYSTEM,
                    agents.REVIEWER_TOOLS if not nudge else [],
                    messages,
                    s.reviewer_max_tool_calls,
                    agents.SUBMIT_REVIEW,
                )
                if result.terminal is not None:
                    return result.terminal
        return None

    def report(self, issue: str, facts: dict[str, Any]) -> dict[str, Any] | None:
        """The reporter's structured report (agents.SUBMIT_REPORT), or None if it gave none."""
        s = self.settings
        content = (
            f"{issue}\n\nFacts (from the pipeline, verified where it says so):\n"
            + json.dumps(facts, indent=1)
        )
        messages: list[dict[str, Any]] = [{"role": "user", "content": content}]
        with agent_span("reporter"):
            for nudge in (False, True):
                if nudge:
                    add_user(messages, [text_block("Call submit_report now.")])
                result = self.loop(
                    "reporter",
                    s.reporter_model,
                    s.reporter_effort,
                    agents.REPORTER_SYSTEM,
                    [],
                    messages,
                    0,
                    agents.SUBMIT_REPORT,
                )
                if result.terminal is not None:
                    return result.terminal
        return None


def run_team(prompt: str, settings: Settings, client: ModelClient | None = None) -> AgentRun:
    """Run the whole team on one task prompt (see backtest.runner.issue_prompt)."""
    team = Team(settings, client or anthropic_client(settings))
    run = team.run
    facts: dict[str, Any] = {}
    try:
        triage = team.triage(prompt)
        facts["triage"] = run.triage = triage
        if triage is None:
            run.stopped = "triage_missing"
        elif triage["label"] == "bug":
            facts["reproduction"] = team.reproduce(prompt, triage)
        facts["result"] = result = final_result(run)
        run.report = team.report(prompt, facts)
        if result["verified"]:
            result.update(held_back(run))
        run.final_text = render_report(run, result)
    except StopRun as stop:
        run.stopped = stop.reason
    except Exception as exc:
        reason = api_error_reason(exc)
        if reason is None:
            raise
        run.stopped = reason
    run.triage = facts.get("triage")
    return run


def render_report(run: AgentRun, result: dict[str, Any]) -> str:
    """The maintainer's Markdown. The heading and the test come from `result`, not the model."""
    if run.report is None:
        return ""
    label = run.triage["label"] if run.triage else None
    return report.render(
        run.report,
        verified=result["verified"],
        label=label,
        test_path=result.get("test_path"),
        test_code=result.get("test_code"),
        tighten=run.tighten if result["verified"] else "",
        expected_failure=result.get("expected_failure", ""),
        expected_note=result.get("expected_note", ""),
    )


def held_back(run: AgentRun) -> dict[str, str]:
    """The verified test marked as an expected failure, when it passes in the sandbox that way
    on the current code (the backtests check that it then fails with the real fix)."""
    from .expected_failure import mark
    from .tools.sandbox import check_expected_failure

    ok = [r["result"] for r in run.repro_results if r.get("status") == "ok"]
    last = ok[-1] if ok else {}
    repo_dir, path, code = last.get("repo_dir"), last.get("test_path"), last.get("test_code")
    if not (repo_dir and path and code):
        return {}
    try:
        marked = mark(Path(repo_dir), path, code)
        if marked.code is None:
            return {"expected_note": marked.note}
        if not check_expected_failure(repo_dir, path, marked.code)["passes"]:
            return {}
    except (OSError, ValueError, subprocess.SubprocessError):
        return {}
    return {"expected_failure": marked.code, "expected_note": marked.note}


def final_result(run: AgentRun) -> dict[str, Any]:
    """The sandbox's and the reviewer's verdict on the last attempt, stated for the reporter."""
    ok = [r["result"] for r in run.repro_results if r.get("status") == "ok"]
    if not ok:
        return {"verified": False, "verdict": "no_attempt"}
    last = ok[-1]
    verified = last["verdict"] == "reproduced" and run.accepted is True
    return {
        "verified": verified,
        "verdict": last["verdict"],
        "reviewer_accepted": run.accepted,
        "test_path": last["test_path"],
        "test_code": last.get("test_code", ""),
    }


def result_text(result: dict[str, Any]) -> str:
    """A tool result as the model sees it."""
    body = json.dumps(result, ensure_ascii=False, default=str)
    if len(body) > MAX_TOOL_RESULT_CHARS:
        body = body[:MAX_TOOL_RESULT_CHARS] + " ... [truncated]"
    return body


def tool_result(tool_use_id: str, result: dict[str, Any]) -> dict[str, Any]:
    body = result_text(result)
    block: dict[str, Any] = {"type": "tool_result", "tool_use_id": tool_use_id, "content": body}
    if result.get("status") == "error":
        block["is_error"] = True
    return block


def text_block(text: str) -> dict[str, Any]:
    return {"type": "text", "text": text}


def add_user(messages: list[dict[str, Any]], blocks: list[dict[str, Any]]) -> None:
    """Append user content, merging into the last message if it is already the user's turn."""
    if messages and messages[-1]["role"] == "user":
        last = messages[-1]
        if isinstance(last["content"], str):
            last["content"] = [text_block(last["content"])]
        last["content"].extend(blocks)
    else:
        messages.append({"role": "user", "content": blocks})


def agent_span(name: str) -> Any:
    return TRACER.start_as_current_span(
        f"invoke_agent {name}",
        attributes={"gen_ai.operation.name": "invoke_agent", "gen_ai.agent.name": name},
    )
