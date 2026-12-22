"""Summarise backtest results (JSONL from runner.run_backtest) into metrics and Markdown."""

import json
import math
import statistics
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ..report import is_useful


@dataclass(frozen=True)
class Summary:
    cases: int
    verified: int  # reproduced, and the test passes once the real fix is applied
    reproduced: int  # sandbox verdict "reproduced" (verified or not)
    verdicts: dict[str, int]
    total_tokens: int
    tokens_per_case: float
    latency_p50_s: float
    latency_p95_s: float
    models: frozenset[str] = frozenset()
    not_verified: int = 0  # cases where no test was claimed
    useful_failures: int = 0  # ...whose report names the code and what is missing (bar 4)
    measured: bool = True  # token counts and latencies were recorded for every case
    near_copies: int = 0  # verified tests that nearly copy the maintainers' own test

    @property
    def verified_rate(self) -> float:
        return self.verified / self.cases if self.cases else 0.0

    @property
    def precision(self) -> float:
        """Of the reproductions claimed by the sandbox, the share the real fix confirms."""
        return self.verified / self.reproduced if self.reproduced else 0.0

    @property
    def precision_interval(self) -> tuple[float, float]:
        """95% Wilson interval for precision: with few claims, 100% can mean much less."""
        return wilson_interval(self.verified, self.reproduced)


def wilson_interval(successes: int, trials: int, z: float = 1.96) -> tuple[float, float]:
    """Wilson score interval for a proportion; (0, 1) when there are no trials."""
    if not 0 <= successes <= trials:
        raise ValueError(f"need 0 <= successes <= trials, got {successes}/{trials}")
    if trials == 0:
        return 0.0, 1.0
    p = successes / trials
    denominator = 1 + z * z / trials
    centre = (p + z * z / (2 * trials)) / denominator
    margin = z * math.sqrt(p * (1 - p) / trials + z * z / (4 * trials * trials)) / denominator
    return max(0.0, centre - margin), min(1.0, centre + margin)


def interval_text(interval: tuple[float, float]) -> str:
    low, high = interval
    return f"95% CI {low:.0%}–{high:.0%}"


def load_results(path: str | Path) -> list[dict[str, Any]]:
    """Read results, keeping the latest row per case (resumed runs append retried cases)."""
    lines = Path(path).read_text(encoding="utf-8").splitlines()
    rows = [json.loads(line) for line in lines if line]
    return list({row["case_id"]: row for row in rows}.values())


def summarize(results: list[dict[str, Any]]) -> Summary:
    measured = all(
        r.get("prompt_tokens") is not None and r.get("latency_s") is not None for r in results
    )
    tokens = [(r["prompt_tokens"] or 0) + (r["output_tokens"] or 0) for r in results]
    latencies = sorted(r["latency_s"] or 0.0 for r in results)
    failures = [r for r in results if r["verdict"] != "reproduced"]
    return Summary(
        cases=len(results),
        verified=sum(1 for r in results if r["fail_to_pass"] is True),
        reproduced=sum(1 for r in results if r["verdict"] == "reproduced"),
        verdicts=dict(Counter(r["verdict"] for r in results).most_common()),
        total_tokens=sum(tokens),
        tokens_per_case=statistics.fmean(tokens) if tokens else 0.0,
        latency_p50_s=_percentile(latencies, 50),
        latency_p95_s=_percentile(latencies, 95),
        models=frozenset(r["models"] for r in results if r.get("models")),
        not_verified=len(failures),
        useful_failures=sum(1 for r in failures if is_useful(r.get("report"), r.get("label"))),
        measured=measured,
        near_copies=sum(1 for r in results if r["fail_to_pass"] is True and r.get("near_copy")),
    )


def render_markdown(results: list[dict[str, Any]], title: str) -> str:
    s = summarize(results)
    lines = [
        f"# {title}",
        "",
        (
            f"**Verified reproductions: {s.verified}/{s.cases} ({s.verified_rate:.0%})**: the"
            " agents' test fails on the buggy commit and passes once the real fix is applied."
        ),
        "",
        "| Metric | Value |",
        "|---|---|",
        f"| Models (coordinator/worker) | {', '.join(sorted(s.models)) or 'n/a'} |",
        f"| Cases | {s.cases} |",
        f'| Sandbox said "reproduced" | {s.reproduced} |',
        (
            f"| ...confirmed by the real fix (precision) | {s.verified} ({s.precision:.0%}, "
            f"{interval_text(s.precision_interval)}) |"
        ),
        *(
            [
                f"| ...of which nearly copy the maintainers' own test (may be recalled) | {s.near_copies} |"
            ]
            if s.near_copies
            else []
        ),
        f"| Outcomes | {', '.join(f'{k}: {v}' for k, v in s.verdicts.items())} |",
        (
            f"| Useful reports when no test was claimed (code and what is missing named) | {s.useful_failures} "
            f"of {s.not_verified} |"
        ),
        *(
            [
                f"| Tokens, total / per case | {s.total_tokens:,} / {s.tokens_per_case:,.0f} |",
                f"| Latency per case, p50 / p95 | {s.latency_p50_s:.0f}s / {s.latency_p95_s:.0f}s |",
            ]
            if s.measured
            else ["| Tokens and latency | not recorded |"]
        ),
        "",
        "## Cases",
        "",
        "| Case | Label | Verdict | Fail→pass | Attempts | LLM calls | Tokens | Time | Stopped |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for r in results:
        f2p = {True: "✅", False: "❌", None: "–"}[r["fail_to_pass"]]
        if r["fail_to_pass"] and r.get("near_copy"):
            f2p += " (near-copy)"
        tokens = (
            f"{r['prompt_tokens'] + r['output_tokens']:,}"
            if r["prompt_tokens"] is not None
            else "–"
        )
        latency = f"{r['latency_s']:.0f}s" if r["latency_s"] is not None else "–"
        calls = r["llm_calls"] if r["llm_calls"] is not None else "–"
        lines.append(
            f"| {r['case_id']} | {r.get('label') or ''} | {r['verdict']} | {f2p} "
            f"| {r['attempts']} | {calls} | {tokens} | {latency} "
            f"| {r['stopped'] or r.get('error') or ''} |"
        )
    return "\n".join(lines) + "\n"


def _percentile(sorted_values: list[float], pct: int) -> float:
    if not sorted_values:
        return 0.0
    index = round((len(sorted_values) - 1) * pct / 100)
    return float(sorted_values[index])
