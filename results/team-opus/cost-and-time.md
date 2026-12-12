# Cost and time per issue (bar 5): an estimate

Bar 5 asks for under $0.50 and under 5 minutes per issue, median. This page estimates both for
the default team (triager and reporter on Claude Haiku 5.5 at low effort, reproducer and reviewer
on Claude Opus 5.5 at high effort) on the 106 backtest issues, with the current rules.

**Estimate: about $0.27 and 4 minutes per issue at the median ($0.32 and 4.4 minutes for issues
triaged as bugs). If the reproducer thinks twice as long as assumed, it is about $0.47 and 7
minutes, which misses the time bar.**

| | Median | 90th percentile | Most expensive issue |
|---|---|---|---|
| API cost, default team | $0.27 | $0.48 | $1.13 |
| API cost, every agent on Opus 5.5 | $0.37 | $0.61 | $1.27 |
| API cost, default team, twice the thinking | $0.47 | $0.82 | $1.93 |
| Time, default team | 3.8 min | 6.7 min | |
| Time, default team, twice the thinking | 6.8 min | 12.0 min | |

Where the money goes (default team, mean per issue): reproducer $0.30, reviewer $0.06, triager
under $0.01, reporter under $0.01. The reproducer's own reasoning is most of it.

## How it is estimated

`issue-to-repro backtest estimate` rebuilds, for each issue, the conversation every agent would
have had for the steps recorded in that issue's run: the same prompts, tool schemas, issue text,
code reads, test runs and hand-offs. It counts tokens and prices them as `team.py` calls the API,
with prompt caching (a cache write at 1.25 times the input price, a cache read at 0.1 times).
Per-case rows are in [`cost-estimate.jsonl`](cost-estimate.jsonl).

What is measured and what is assumed:

| Part | Source |
|---|---|
| Number of model calls, prompt text, code read, test code written | Recorded steps of each issue |
| Tokens | Characters divided by 3 (an approximation of Claude's tokenizer) |
| Reasoning per call | Assumed: 2,000 tokens at high effort, 400 at low effort, plus 150 of text |
| Model time | Assumed: 2 s to the first token, then 60 tokens a second on Opus, 200 on Haiku |
| Environment setup | Measured on 16 issues with an empty package cache: median 2.1 s, slowest 9.3 s |
| Sandbox | Measured on the same 16: median 1.7 s for the three runs, slowest 4.2 s; 3 s added per attempt for starting the container |

The estimate leans high where it can: every tool call is counted as its own model call, and the
reproducer is charged for reading again everything the triager read. The reasoning allowance is
the largest unknown, which is why the table shows a run with twice as much. Time on GitHub Actions
also includes starting the runner and installing issue-to-repro, which this leaves out.

A run with an API key records the exact tokens, cost and time of every call (`backtest run`), and
replaces this estimate.

## What would make it cheaper and quicker

- **Reproducer effort.** The reproducer runs at high effort; most of the cost and time is its
  reasoning. Medium effort would cut both; whether the results hold up at that level needs a
  backtest run.
- **Fewer rounds.** Issues with several attempts cost the most (the costliest took 8 attempts).
  The reviewer's feedback ends most of them in one more round.
