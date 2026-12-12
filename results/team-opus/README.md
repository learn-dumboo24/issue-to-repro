# Backtest: Claude agent team on Opus 5.5 (106 issues, 9 repositories)

Every agent in the team (triager, reproducer, reviewer, reporter) ran on Claude Opus 5.5.
Each case is a GitHub issue that maintainers later fixed. The team got the issue and the code as it
was before the fix, with the history hidden. A test only counts as **verified** when it fails on that
code and passes once the maintainers' real fix is applied.

**64 of 66 tests the team claimed are confirmed by the real fix (97%, 95% CI 90% to 99%).**

| Repository | Issues | Triaged as bug | Test claimed | Confirmed by the real fix |
|---|---|---|---|---|
| python-attrs/attrs | 25 | 9 | 9 | 9 |
| pallets/click | 36 | 27 | 23 | 23 |
| pallets/flask | 1 | 1 | 1 | 1 |
| pallets/jinja | 1 | 1 | 1 | 1 |
| marshmallow-code/marshmallow | 6 | 3 | 3 | 3 |
| more-itertools/more-itertools | 4 | 2 | 2 | 2 |
| Textualize/rich | 4 | 4 | 4 | 4 |
| python-poetry/tomlkit | 25 | 21 | 19 | 17 |
| pallets/werkzeug | 4 | 4 | 4 | 4 |
| **All 9** | **106** | **72** | **66** | **64** |

The per-case results are in the `.jsonl` files next to this page, one per repository, with each
test's code, the sandbox verdict, the fail-to-pass check and whether the reviewer accepted it.

## Against the product bars ([docs/PRODUCT.md](../../docs/PRODUCT.md))

| Bar | Target | Result | Met? |
|---|---|---|---|
| 1. Trust | 95% of claimed tests are correct | 64 of 66 (97%) | Yes, on this sample |
| 2. Reach | 60% of reproducible bugs, 8+ repositories | 64 of 106 issues (60%), 64 of 72 triaged bugs (89%), 9 repositories | Yes |
| 3. Zero setup | 90% of Python projects with no config | 106 of 106 checkouts built and ran a test with no config | Yes |
| 4. Useful when it fails | Report names the code and what is missing | Not measured in this run | Open |
| 5. Cost and time | Under $0.50 and 5 minutes per issue | Not measured in this run | Open |

## What went wrong

- **Two tests over-asserted (tomlkit#449, tomlkit#546).** Both failed for the right reason before
  the fix but still failed after it. In #449 the test pinned the exact layout of a multi-line comment,
  and the maintainers' fix lays it out differently. In #546 the test pinned key order in a case the
  fix did not change. The reviewer accepted both. These are the cases the reviewer should learn to
  reject: an assertion on exact output that the issue does not spell out.
- **The reviewer caught bad tests before they counted.** It rejected tests that asserted the buggy
  behaviour (click#3403), mocked internals (click#3571), or hid failures behind `try`/`except`
  (attrs#1284, attrs#965). Each was rewritten in a later round, or the team gave up.
- **Triage turns some real bugs away.** 34 issues were triaged as feature requests, questions or
  needing more information. Most are right: the datasets include feature work. But the maintainers'
  labels or the titles suggest a few were bugs, for example attrs#716 and attrs#1326 (both labelled
  Bug by the maintainers), tomlkit#377 (an empty table dumped) and tomlkit#720 (invalid UTF-8
  decoded silently). Reach is lost there, not in reproduction.
- **The team gave up on 6 bugs** (click#1992, #3043, #3403, #3802, tomlkit#333, #505). It made no
  false claim on any of them.

## Run it yourself

```bash
uv run issue-to-repro backtest run --dataset datasets/click.jsonl \
  --source workspace/_sources/click --out results/click.jsonl
uv run issue-to-repro backtest report --results results/click.jsonl --title "Click backtest"
```

Set `ANTHROPIC_API_KEY`, and set `TRIAGER_MODEL` and `REPORTER_MODEL` to `claude-opus-5-5` to
put every agent on Opus 5.5 as in this run.
