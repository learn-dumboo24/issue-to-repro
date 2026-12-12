# Backtest: Claude agent team on Opus 5.5 (106 issues, 9 repositories)

Every agent in the team (triager, reproducer, reviewer, reporter) ran on Claude Opus 5.5.
Each case is a GitHub issue that maintainers later fixed. The team got the issue and the code as it
was before the fix, with the history hidden. A test only counts as **verified** when it fails on that
code and passes once the maintainers' real fix is applied.

**With the current rules, 70 of 72 tests the team claimed are confirmed by the real fix (97%,
95% CI 90% to 99%), and 70 of 106 issues end with a verified test (66%).**

There are two result sets:

- [`run-1/`](run-1): the first full run, with the first version of the triage and review rules.
- [`final/`](final): the current rules. The 34 issues that run 1 turned away at triage were triaged
  again with the current triage rules; 8 of them became bugs and went through the whole team. The
  other 72 issues keep their run-1 results.

| Repository | Issues | Triaged as bug | Test claimed | Confirmed by the real fix |
|---|---|---|---|---|
| python-attrs/attrs | 25 | 12 | 11 | 11 |
| pallets/click | 36 | 28 | 24 | 24 |
| pallets/flask | 1 | 1 | 1 | 1 |
| pallets/jinja | 1 | 1 | 1 | 1 |
| marshmallow-code/marshmallow | 6 | 5 | 4 | 4 |
| more-itertools/more-itertools | 4 | 2 | 2 | 2 |
| Textualize/rich | 4 | 4 | 4 | 4 |
| python-poetry/tomlkit | 25 | 23 | 21 | 19 |
| pallets/werkzeug | 4 | 4 | 4 | 4 |
| **All 9 (final)** | **106** | **80** | **72** | **70** |
| All 9 (run 1) | 106 | 72 | 66 | 64 |

Each `.jsonl` file holds one repository's cases: the test's code, the sandbox verdict, the
fail-to-pass check, the triage label and the maintainer's report, both as structured fields and as
the rendered comment.

## Against the product bars ([docs/PRODUCT.md](../../docs/PRODUCT.md))

| Bar | Target | Result (final rules) | Met? |
|---|---|---|---|
| 1. Trust | 95% of claimed tests are correct | 70 of 72 (97%) confirmed by the real fix; on a review of 20 of them, 16 committable as written and all 20 test the right bug ([spot check](spot-check.md)) | Confirmed by the fix, yes; "as written" not yet; human review still to do |
| 2. Reach | 60% of reproducible bugs, 8+ repositories | 70 of 106 issues (66%), 70 of 80 triaged bugs (88%), 9 repositories | Yes |
| 3. Zero setup | 90% of Python projects with no config | 106 of 106 checkouts built and ran a test with no config | Yes |
| 4. Useful when it fails | Report names the code and what is missing | 34 of 34 issues with no test claimed (run 1: 40 of 40) | Yes, by an automatic check; human review still to do |
| 5. Cost and time | Under $0.50 and 5 minutes per issue | Estimated $0.27 and 3.8 minutes median for the default team ([details](cost-and-time.md)) | Yes on the estimate; misses on time if reasoning runs twice as long |

Bar 4 is checked in code (`issue_to_repro.report.is_useful`): the report must point at a file in the
repository, and unless the issue is a feature request or a duplicate, it must name what is missing
or ask the reporter a question that settles a cause. The check says the report has the right parts,
not that each part is right.

## What went wrong

- **Two tests over-asserted (tomlkit#449, tomlkit#546).** Both failed for the right reason before
  the fix but still failed after it. In #449 the test pinned the exact layout of a multi-line comment,
  and the maintainers' fix lays it out differently. In #546 the test pinned key order in a case the
  fix did not change. The reviewer now has a rule against pinning output the issue does not spell
  out. Re-run on all 66 run-1 claims, it still accepted these two, because both tests assert what the
  reporter wrote; nothing in the issue text says the maintainers would fix it another way.
- **The stricter reviewer also rejected two correct tests** (attrs#965, click#1138). In the full
  team, a rejection sends the test back for a rewrite, so this costs a round, not a result. That
  rewrite was not run here.
- **The triage rules were tuned on these same issues.** The first change to triage made 15 of the
  34 turned-away issues bugs, and 2 of their tests were wrong (attrs#716 is breakage on a new Python
  version, attrs#813 a change to the project's own tests). Both kinds are now feature requests by
  rule. The current rules turn 8 of the 34 into bugs: 6 got a confirmed test, 1 gave up (attrs#1326)
  and 1 test was invalid (marshmallow#1442). Because the rules were adjusted on these issues, treat
  the reach gain as an upper bound until it holds on new issues.
- **The team gave up on 7 bugs** (click#1992, #3043, #3403, #3802, tomlkit#333, #505, attrs#1326). It
  made no false claim on any of them.

## Run it yourself

```bash
export ANTHROPIC_API_KEY=...
export TRIAGER_MODEL=claude-opus-5-5 REPORTER_MODEL=claude-opus-5-5   # every agent on Opus 5.5
uv run issue-to-repro backtest run --dataset datasets/click.jsonl \
  --source workspace/_sources/click --out results/click.jsonl
uv run issue-to-repro backtest report --results results/click.jsonl --title "Click backtest"
```

Token counts and timings are left out of these files; `backtest run` records them for your own runs.
