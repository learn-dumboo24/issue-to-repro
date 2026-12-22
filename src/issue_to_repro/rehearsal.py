"""A rehearsal of /repro with canned model replies: everything but the model is real.

The workflow steps, the install, the Docker sandbox, the SDK's streaming code and the result page
all run as in a live /repro. Only the Claude API is replaced, by a local transport that answers
each agent from a script: the triager files a triage, the reproducer runs a hand-written test with
run_reproduction, the reviewer accepts it and the reporter files a report. A rehearsal needs no
API key and costs nothing, so CI can run it on every change (.github/workflows/rehearse.yml).

A script (rehearsals/<name>/script.json) holds `triage`, `test_path`, `test_file` (beside the
script) and `report`; `event.json` beside it is the /repro comment event.
"""

from __future__ import annotations

import json
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

from . import agents
from .backtest.runner import AgentRun
from .config import Settings

Reply = dict[str, Any]  # one assistant turn: {"text": ...} or {"tool": name, "input": {...}}

REHEARSAL_KEY = "rehearsal-no-key"  # never sent anywhere: the transport is local


def load_script(path: Path) -> dict[str, Any]:
    script: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    script["test_code"] = (path.parent / script["test_file"]).read_text(encoding="utf-8")
    return script


def replies(script: dict[str, Any], checkout: Path) -> dict[str, list[Reply]]:
    """Each agent's turns, in order. The last turn repeats if an agent is asked again."""
    run = {
        "repo_dir": str(checkout),
        "test_relpath": script["test_path"],
        "test_code": script["test_code"],
    }
    return {
        "triager": [{"tool": "report_triage", "input": script["triage"]}],
        "reproducer": [{"tool": "run_reproduction", "input": run}, {"text": "Reproduced."}],
        "reviewer": [
            {
                "tool": "submit_review",
                "input": {"accept": True, "reason": "Rehearsal: the hand-written test.", "fix": ""},
            }
        ],
        "reporter": [{"tool": "submit_report", "input": script["report"]}],
    }


AGENT_BY_SYSTEM = {
    agents.TRIAGER_SYSTEM: "triager",
    agents.REPRODUCER_SYSTEM: "reproducer",
    agents.REVIEWER_SYSTEM: "reviewer",
    agents.REPORTER_SYSTEM: "reporter",
}


def _sse(*events: dict[str, Any]) -> bytes:
    return b"".join(f"event: {e['type']}\ndata: {json.dumps(e)}\n\n".encode() for e in events)


def stream_for(reply: Reply, model: str, number: int) -> bytes:
    """The Messages API's event stream for one canned turn."""
    message: dict[str, Any] = {
        "id": f"msg_rehearsal_{number}",
        "type": "message",
        "role": "assistant",
        "model": model,
        "content": [],
        "stop_reason": None,
        "stop_sequence": None,
        "usage": {"input_tokens": 1000, "output_tokens": 0},
    }
    if "tool" in reply:
        block = {"type": "tool_use", "id": f"toolu_rehearsal_{number}", "name": reply["tool"],
                 "input": {}}  # fmt: skip
        delta = {"type": "input_json_delta", "partial_json": json.dumps(reply["input"])}
        stop = "tool_use"
    else:
        block = {"type": "text", "text": ""}
        delta = {"type": "text_delta", "text": reply["text"]}
        stop = "end_turn"
    return _sse(
        {"type": "message_start", "message": message},
        {"type": "content_block_start", "index": 0, "content_block": block},
        {"type": "content_block_delta", "index": 0, "delta": delta},
        {"type": "content_block_stop", "index": 0},
        {
            "type": "message_delta",
            "delta": {"stop_reason": stop, "stop_sequence": None},
            "usage": {"output_tokens": 200},
        },
        {"type": "message_stop"},
    )


def transport(queues: dict[str, list[Reply]]) -> Any:
    """An httpx2 transport that plays the API: each request is answered from its agent's queue."""
    import httpx2

    count = 0

    def handle(request: httpx2.Request) -> httpx2.Response:
        nonlocal count
        body = json.loads(request.content)
        if not body.get("stream"):
            return httpx2.Response(400, json={"error": "the team must stream every request"})
        agent = AGENT_BY_SYSTEM.get(body.get("system", ""))
        if agent is None:
            return httpx2.Response(400, json={"error": "unknown system prompt"})
        queue = queues[agent]
        reply = queue.pop(0) if len(queue) > 1 else queue[0]
        count += 1
        stream = stream_for(reply, body["model"], count)
        return httpx2.Response(200, content=stream, headers={"content-type": "text/event-stream"})

    return httpx2.MockTransport(handle)


def run_prompt(script: dict[str, Any], checkout: Path) -> Callable[[str, Settings], AgentRun]:
    """A run_prompt for action.run_issue that runs the real team against the canned API."""

    def run(prompt: str, settings: Settings) -> AgentRun:
        import httpx2
        from pydantic import SecretStr

        from .team import anthropic_client, run_team

        local = settings.model_copy(
            update={
                "anthropic_api_key": SecretStr(REHEARSAL_KEY),
                "claude_api_base_url": "http://rehearsal.invalid",
                "model_retry_attempts": 0,
            }
        )
        http = httpx2.Client(transport=transport(replies(script, checkout)))
        run = run_team(prompt, local, anthropic_client(local, http_client=http))
        for row in run.repro_results:
            # The sandbox's own words, for the run log: a rehearsal that fails must say why.
            result = row.get("result") or {}
            print(f"run_reproduction: {row.get('status')} {result.get('verdict')}", file=sys.stderr)
            print(result.get("last_output_tail") or row.get("error", ""), file=sys.stderr)
        return run

    return run
