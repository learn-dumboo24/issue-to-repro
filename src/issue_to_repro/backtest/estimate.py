"""Estimate what the team's model calls cost for an agent-run case, from its recorded steps.

An agent-run case (agent_eval.py) records every tool call, every reproduction and every hand-off,
but no token counts. This rebuilds the conversation each agent of the team would have had for those
same steps (agents.py prompts, the tool schemas, the issue, each tool's result), counts its tokens
approximately, and prices it with prompt caching, as team.py calls the API.

It is a deliberately conservative estimate:
- every tool call is its own model call (the team may batch several in one);
- the search and read calls before the first test belong to the triager, up to its tool budget,
  and the reproducer starts with their results (agents.code_already_read); any beyond that budget
  the reproducer makes itself;
- each model call is charged a fixed allowance of thinking and text on top of its tool input,
  which an agent-run case cannot measure (`Assumptions`).
Tokens are counted as characters / `chars_per_token`; a real run reports exact usage.
"""

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from .. import agents
from ..config import Settings
from ..tools import TOOL_SCHEMAS, call_tool
from .agent_eval import REPRO_LOG, TOOL_LOG, _read_jsonl, report_prompt
from .pricing import price_of

READ_TOOLS = {"find_code", "search_code", "read_file"}
MAX_TOOL_RESULT_CHARS = 12_000  # as team.MAX_TOOL_RESULT_CHARS


@dataclass(frozen=True)
class Assumptions:
    chars_per_token: float = 3.0
    request_overhead_tokens: int = 500  # tool-use system text the API adds to each request
    thinking_tokens: dict[str, int] = field(
        default_factory=lambda: {"low": 400, "medium": 1_000, "high": 2_000}
    )
    text_tokens: int = 150  # visible text per call besides the tool input
    cache_write_factor: float = 1.25
    cache_read_factor: float = 0.1
    seconds_per_call: float = 2.0  # time to first token
    output_tokens_per_second: dict[str, float] = field(
        default_factory=lambda: {
            "claude-opus-5-6": 60.0,
            "claude-sonnet-5-6": 80.0,
            "claude-opus-5-5": 60.0,
            "claude-haiku-5-5": 200.0,
        }
    )
    # The 5.6 models' tokenizer uses about 30% more tokens for the same text.
    token_factor: dict[str, float] = field(
        default_factory=lambda: {"claude-opus-5-6": 1.3, "claude-sonnet-5-6": 1.3}
    )


@dataclass
class Usage:
    calls: int = 0
    input_tokens: int = 0  # uncached input: the part of each request new since the last call
    cache_read_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float = 0.0
    model_seconds: float = 0.0


class Conversation:
    """One agent's message history, charged call by call."""

    def __init__(
        self,
        agent: str,
        model: str,
        effort: str,
        system: str,
        tools: list[Any],
        a: Assumptions,
    ) -> None:
        self.agent, self.model, self.effort, self.a = agent, model, effort, a
        schemas = [TOOL_SCHEMAS[t] if isinstance(t, str) else t for t in tools]
        self.prefix = len(system) + len(json.dumps(schemas))
        self.history = 0  # characters of messages so far
        self.cached = 0  # tokens cached by the previous call
        self.usage = Usage()

    def tokens(self, chars: int) -> int:
        factor = self.a.token_factor.get(self.model, 1.0)
        return round(chars * factor / self.a.chars_per_token)

    def add(self, text: str) -> None:
        self.history += len(text)

    def call(self, tool_input: Any = None) -> None:
        """One model call; its output (a tool call's input, if any) joins the history."""
        a, u = self.a, self.usage
        price = price_of(self.model)
        prompt = self.tokens(self.prefix + self.history) + a.request_overhead_tokens
        new = prompt - self.cached
        body = json.dumps(tool_input) if tool_input is not None else ""
        output = self.tokens(len(body)) + a.text_tokens + a.thinking_tokens[self.effort]
        u.calls += 1
        u.input_tokens += new
        u.cache_read_tokens += self.cached
        u.output_tokens += output
        u.cost_usd += (
            new * a.cache_write_factor * price.input_per_mtok
            + self.cached * a.cache_read_factor * price.input_per_mtok
            + output * price.output_per_mtok
        ) / 1e6
        speed = a.output_tokens_per_second.get(self.model, 60.0)
        u.model_seconds += a.seconds_per_call + output / speed
        self.cached = prompt
        self.history += len(body) + round(a.text_tokens * a.chars_per_token)

    def tool(self, name: str, args: dict[str, Any], result: dict[str, Any]) -> None:
        self.call(args)
        self.add(json.dumps(result, ensure_ascii=False, default=str)[:MAX_TOOL_RESULT_CHARS])


def _read_result(row: dict[str, Any], checkout: str) -> dict[str, Any]:
    return call_tool(row["tool"], {**row["args"], "repo_dir": checkout})


def estimate_case(case_dir: str | Path, settings: Settings, a: Assumptions) -> dict[str, Any]:
    """Estimated usage per agent and in total for one agent-run case."""
    case_dir = Path(case_dir)
    info = json.loads((case_dir / "case.json").read_text(encoding="utf-8"))
    checkout = info["checkout"]
    task = (case_dir / "task.md").read_text(encoding="utf-8")
    log = _read_jsonl(case_dir / TOOL_LOG)
    attempts = [r for r in _read_jsonl(case_dir / REPRO_LOG)]
    triage_path = case_dir / "triage.json"
    triage = json.loads(triage_path.read_text(encoding="utf-8")) if triage_path.exists() else {}
    first_repro = next((i for i, r in enumerate(log) if r["tool"] == "run_reproduction"), len(log))
    reads = [r for r in log[:first_repro] if r["tool"] in READ_TOOLS]
    s = settings
    agents_used: list[Conversation] = []

    triager = Conversation(
        "triager",
        s.triager_model,
        s.triager_effort,
        agents.TRIAGER_SYSTEM,
        [*agents.TRIAGER_TOOLS, agents.REPORT_TRIAGE],
        a,
    )
    triager.add(task)
    triager_reads: list[tuple[str, dict[str, Any], str]] = []
    for row in reads[: s.triager_max_tool_calls]:
        seen = _read_result(row, checkout)
        triager.tool(row["tool"], row["args"], seen)
        body = json.dumps(seen, ensure_ascii=False, default=str)[:MAX_TOOL_RESULT_CHARS]
        triager_reads.append((row["tool"], row["args"], body))
    triager.call(triage or None)
    agents_used.append(triager)

    if triage.get("label") == "bug":
        reproducer = Conversation(
            "reproducer",
            s.reproducer_model,
            s.reproducer_effort,
            agents.REPRODUCER_SYSTEM,
            [*agents.REPRODUCER_TOOLS, agents.GIVE_UP],
            a,
        )
        reproducer.add(
            task + json.dumps(triage, indent=1) + agents.code_already_read(triager_reads)
        )
        repro_iter = iter(attempts)
        for row in reads[len(triager_reads) :] + log[first_repro:]:
            if row["tool"] == "run_reproduction":
                # The team's tool result carries the test code too (team.Team.tool).
                result: dict[str, Any] = next(repro_iter, {"status": "error"})
                code = (result.get("result") or {}).get("test_code", "")
                reproducer.tool(row["tool"], {**row["args"], "test_code": code}, result)
            elif row["tool"] in READ_TOOLS:
                reproducer.tool(row["tool"], row["args"], _read_result(row, checkout))
        give_up = case_dir / "give_up.json"
        if give_up.exists():
            reproducer.call(json.loads(give_up.read_text(encoding="utf-8")))
        agents_used.append(reproducer)

        reviews = sorted(case_dir.glob("review-*.json"), key=lambda p: int(p.stem.split("-")[1]))
        verified = [r["result"] for r in attempts if r.get("status") == "ok"]
        verified = [r for r in verified if r["verdict"] == "reproduced"]
        for review, attempt in zip(reviews, verified, strict=False):
            reviewer = Conversation(
                "reviewer",
                s.reviewer_model,
                s.reviewer_effort,
                agents.REVIEWER_SYSTEM,
                [*agents.REVIEWER_TOOLS, agents.SUBMIT_REVIEW],
                a,
            )
            reviewer.add(task + attempt.get("test_code", "") + attempt.get("last_output_tail", ""))
            reviewer.call(json.loads(review.read_text(encoding="utf-8")))
            agents_used.append(reviewer)

    reporter = Conversation(
        "reporter", s.reporter_model, s.reporter_effort, "", [agents.SUBMIT_REPORT], a
    )
    reporter.add(report_prompt(case_dir))  # includes the reporter's system prompt
    report_path = case_dir / "report.json"
    reporter.call(
        json.loads(report_path.read_text(encoding="utf-8")) if report_path.exists() else None
    )
    agents_used.append(reporter)

    total = Usage()
    per_agent: dict[str, dict[str, Any]] = {}
    for conv in agents_used:
        for key, value in asdict(conv.usage).items():
            setattr(total, key, getattr(total, key) + value)
        entry = per_agent.setdefault(conv.agent, asdict(Usage()))
        for key, value in asdict(conv.usage).items():
            entry[key] += value
    return {
        "case_id": info["case_id"],
        "label": triage.get("label"),
        "attempts": len(attempts),
        "total": asdict(total),
        "per_agent": per_agent,
    }


def percentile(values: list[float], q: float) -> float:
    ordered = sorted(values)
    if not ordered:
        return 0.0
    k = (len(ordered) - 1) * q / 100
    lo, hi = int(k), min(int(k) + 1, len(ordered) - 1)
    return ordered[lo] + (ordered[hi] - ordered[lo]) * (k - lo)


def summarize(rows: list[dict[str, Any]]) -> dict[str, Any]:
    costs = [r["total"]["cost_usd"] for r in rows]
    seconds = [r["total"]["model_seconds"] for r in rows]
    bugs = [r for r in rows if r["label"] == "bug"]
    return {
        "cases": len(rows),
        "cost_median": percentile(costs, 50),
        "cost_p90": percentile(costs, 90),
        "cost_max": max(costs, default=0.0),
        "cost_median_bugs": percentile([r["total"]["cost_usd"] for r in bugs], 50),
        "model_seconds_median": percentile(seconds, 50),
        "model_seconds_p90": percentile(seconds, 90),
        "calls_median": percentile([r["total"]["calls"] for r in rows], 50),
    }
