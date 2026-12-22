"""Measured cost and time of a backtest, per issue and per agent, from its result rows.

Each row's `usage` holds what the API reported for each agent (team.USAGE_KEYS); this sums and
takes medians across rows, for the run page and the write-up.
"""

from __future__ import annotations

from statistics import median
from typing import Any

AGENTS = ("triager", "reproducer", "reviewer", "reporter")


def usage_markdown(rows: list[dict[str, Any]]) -> str:
    """Per-issue cost and time, then per-agent medians and totals, as Markdown."""
    priced = [r for r in rows if r.get("cost_usd") is not None]
    lines = [
        "| Issue | Label | Verdict | Fix confirms | Cost | Time |",
        "|---|---|---|---|---|---|",
    ]
    for r in rows:
        ftp = r.get("fail_to_pass")
        confirms = "" if ftp is None else ("yes" if ftp else "no")
        cost = f"${r['cost_usd']:.2f}" if r.get("cost_usd") is not None else ""
        lines.append(
            f"| {r['case_id']} | {r.get('label') or ''} | {r['verdict']} | {confirms} | {cost} "
            f"| {_minutes(r.get('latency_s') or 0.0)} |"
        )
    if not priced:
        return "\n".join(lines)
    costs = [r["cost_usd"] for r in priced]
    times = [r.get("latency_s") or 0.0 for r in priced]
    claimed = [r for r in rows if r["verdict"] == "reproduced" and r.get("accepted")]
    confirmed = [r for r in claimed if r.get("fail_to_pass")]
    lines += [
        "",
        (
            f"**{len(rows)} issues: ${sum(costs):.2f} in all; per issue at the median ${median(costs):.2f} "
            f"and {_minutes(median(times))}, at most ${max(costs):.2f} and {_minutes(max(times))}. "
            f"{len(confirmed)} of {len(claimed)} claimed tests confirmed by the real fix.**"
        ),
        "",
        (
            "| Agent | Issues | Calls (median) | Output tokens (median) | Waiting on the API (median) "
            "| Cost (median) | Cost (all) |"
        ),
        "|---|---|---|---|---|---|---|",
    ]
    for agent in AGENTS:
        used: list[dict[str, float]] = [
            r["usage"][agent] for r in rows if (r.get("usage") or {}).get(agent)
        ]
        if not used:
            continue
        lines.append(
            f"| {agent} | {len(used)} | {median(u['calls'] for u in used):g} "
            f"| {median(u['output_tokens'] for u in used):,.0f} "
            f"| {median(u['seconds'] for u in used):.0f} s "
            f"| ${median(u['cost_usd'] for u in used):.3f} | ${sum(u['cost_usd'] for u in used):.2f} |"
        )
    return "\n".join(lines)


def _minutes(seconds: float) -> str:
    return f"{int(seconds // 60)} min {int(seconds % 60):02d} s"
