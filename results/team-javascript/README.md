# Backtest: JavaScript and TypeScript (50 issues, 7 repositories)

The same Claude agent team as the [Python backtest](../team-opus/README.md), every agent on Claude
Opus 5.5, run on JavaScript and TypeScript projects tested with vitest or jest. Each case is a GitHub
issue that maintainers later fixed. The team got the issue and the code as it was before the fix,
with the history hidden. A test only counts as **verified** when it fails on that code and passes
once the maintainers' real fix is applied.

> **Later runs:** after the fixes this run led to, the team ran on 497 more issues it had not seen.
> On run 3, 31 of 32 claimed tests are confirmed by the real fix (97%); on run 4, 27 of 31 (87%);
> on run 5, 17 of 20 (85%); on run 6, 21 of 27 (78%); on run 7, 21 of 22 (95%); on run 8, with five new repositories, 28 of 28 (100%); on run 9, 28 of 29 (97%), leaving out one test that nearly copies the maintainers' own; on run 10, 23 of 29 (79%), after an AI-assisted review and a [recheck](recheck-test-env/README.md) that runs each test the way the project runs it; on run 11, with every agent on Opus 5.6 and that test runner from the start, 33 of 37 (89%), after an AI-assisted review found a test that fails on React 17. The five jotai tests confirmed in runs 8 to 10 were rerun on React 17.0.0 with Testing Library 12.1.4, as jotai's CI does, and none fails with the fix: #1359 fails before it and passes with it, #1235 passes either way because its bug shows only on React 18, and #1956, #2014 and #2168 do not use React ([rows](recheck-react17.jsonl)). See
> [runs 2 and 3](run-3/README.md), [run 4](run-4/README.md), [run 5](run-5/README.md),
> [run 6](run-6/README.md), [run 7](run-7/README.md), [run 8](run-8/README.md), [run 9](run-9/README.md), [run 10](run-10/README.md) and [run 11](run-11/README.md).

**33 of 37 tests the team claimed are confirmed by the real fix (89%, 95% CI 75% to 96%), and 33
of 50 issues end with a verified test (66%). An independent review found 19 of 20 confirmed tests
committable as written.**

The 50 issues are a random sample (seed 17) of the 233 in the seven JavaScript datasets, which CI
builds from [`datasets/sources-js.json`](../../datasets/sources-js.json). The prompts are the ones
in `src/issue_to_repro/agents.py` on this branch, unchanged during the run.

| Repository | Runner | Issues | Triaged as bug | Test claimed | Confirmed by the real fix |
|---|---|---|---|---|---|
| colinhacks/zod | vitest (typecheck mode) | 10 | 8 | 8 | 8 |
| iamkun/dayjs | jest | 8 | 6 | 6 | 5 |
| immerjs/immer | jest | 8 | 7 | 7 | 6 |
| jquense/yup | jest | 6 | 6 | 6 | 5 |
| remeda/remeda | vitest (a monorepo for #1398) | 8 | 2 | 2 | 1 |
| unjs/h3 | vitest | 5 | 4 | 4 | 4 |
| unjs/ufo | vitest | 5 | 4 | 4 | 4 |
| **All 7** | | **50** | **37** | **37** | **33** |

Each `.jsonl` file holds one repository's cases in the same format as the Python results: the
test's code, the sandbox verdict, the fail-to-pass check, the triage label and the maintainer's
report.

## Against the product bars ([docs/PRODUCT.md](../../docs/PRODUCT.md))

| Bar | Target | Result | Met? |
|---|---|---|---|
| 1. Trust | 95% of claimed tests are correct | 33 of 37 (89%) confirmed by the real fix; 19 of 20 committable as written ([spot check](#spot-check)) | No on the fix check; yes on "as written" |
| 2. Reach | 60% of reproducible bugs, 8+ repositories | 33 of 50 issues (66%), 33 of 37 triaged bugs (89%), 7 repositories | Yes on the rate |
| 3. Zero setup | 90% of projects with no config | 50 of 50 checkouts installed and ran a test with no config, after the runner fixes below | Yes |
| 4. Useful when it fails | Report names the code and what is missing | 13 of 13 issues with no test claimed | Yes, by the automatic check |
| 5. Cost and time | Under $0.50 and 5 minutes per issue | Estimated $0.38 and about 5.5 minutes median ([below](#cost-and-time)) | Cost yes; time no |

Bar 4 uses the same check as Python (`issue_to_repro.report.is_useful`). All 13 issues without a
test were triaged away (12 feature requests, 1 question), so every report only had to name the code.

## What went wrong

- **Three tests assert what the reporter asked for, and the maintainers fixed it another way.**
  This is the same failure as tomlkit#449 and #546 in Python, and three times as common here.
  - yup#768 asks that `oneOf([null])` print `null` in its error message. The maintainers instead
    made `nullable()` accept `null` in `oneOf`, so there is no error message to check.
  - dayjs#1159 reports `dayjs.tz` misreading `'10/15/2020 12:30 PM'`. The fix adds support for an
    explicit parse format; the reporter's call without one still gives the old answer.
  - immer#628 reports a hang and expects the element removed. The fix stops the hang, but the
    nested producer still keeps the element, and the maintainers' own test says so in a comment.
    A test that only checked that the call returns would have been confirmed.
- **One fix needed a new dependency (remeda#719).** The fix bumps `type-fest` as well as changing
  source files, and the fix check applies source files only. With `type-fest` 4.20 installed by
  hand, the test passes on the fix. It counts as not confirmed above; counting it, the rate is 34
  of 37 (92%).
- **The runner had bugs that the run found, and the affected cases ran again from the start.**
  Each fix has a test in `tests/test_node.py`. The first batch of 18 issues ran against a workspace
  setting that refused every tool call and was rerun in full. After that:
  - Installs failed for h3: its newest versions need Node 24, pnpm's strict layout hid vite from
    old vitest, and the json report went to a file the project's config named. h3#197, #1603 and
    #1645 ran again.
  - vitest 0.x refuses flags it does not know, such as `--no-color` (ufo#52 ran again).
  - zod runs vitest in typecheck mode, which adds a passing type-only copy of every test, so every
    real failure read as "some tests passed". The runner now ignores passing type-only copies, and
    all 7 zod bugs ran again; all 7 then reproduced. Before the fix, 4 of them had given up.
  - This machine's own `NODE_OPTIONS` reached the tests, and old vitest refuses them in worker
    threads, so ufo#148 collected no tests. Test runs no longer inherit `NODE_OPTIONS`.
  - remeda#1398 is a monorepo whose root package names no test runner, so setup failed. Tests in a
    monorepo now run from the nearest package that names vitest or jest.
  None of these changed the agents' prompts or the reviewer's rules.
- **The reviewer rejected two tests (dayjs#915, zod#5965)**, one for setup the failure did not
  need and one for assertions that passed on the buggy code. Both were rewritten and confirmed.

## Spot check

A separate agent judged a random 20 of the 33 confirmed tests as a maintainer would, with the
issue, the test, the maintainers' fix and their own test changes in front of it. 19 were
"correct" (committable as written) and 1 "minor edit": ufo#9 checks a substring where the issue
gives the exact expected URL. 0 were wrong. That is 95% (Wilson 95% CI 76% to 99%), against 16 of
20 on the Python run, which ran before the reproducer's rule to keep only what the failure needs.
The verdicts are in [`spot-check/`](spot-check/). This is a model's review, not a human's.

## Cost and time

Estimated with `issue-to-repro backtest estimate`, the same method and assumptions as the [Python
estimate](../team-opus/cost-and-time.md): the default team (triager and reporter on Claude Haiku 5.5
at low effort, reproducer and reviewer on Claude Opus 5.5 at high effort), every recorded step
rebuilt and priced with prompt caching. Per-case rows are in
[`cost-estimate.jsonl`](cost-estimate.jsonl).

| | Median | 90th percentile | Most expensive issue |
|---|---|---|---|
| API cost, default team | $0.38 | $0.59 | $1.06 |
| API cost, issues triaged as bugs | $0.43 | | |
| Model time, default team | 5.1 min | 8.0 min | |

Setup and test runs were measured on 13 confirmed issues (2 per repository, 1 for remeda) on a fresh
checkout with empty npm and yarn caches. pnpm may have used its shared store, so pnpm projects
(zod, h3, ufo) may read low. Rows are in
[`setup-and-sandbox-times.jsonl`](setup-and-sandbox-times.jsonl).

| | Median | Slowest |
|---|---|---|
| Install with the project's lockfile | 19 s | 45 s (immer) |
| Three runs of the test | 4.6 s | 24 s (zod, whose typecheck mode runs tsc) |

So the median issue takes about 5.5 minutes end to end, over the 5-minute bar. The reproducer is
most of both cost and time (mean $0.29 of $0.34): JavaScript issues took a median of 13.5 model
calls against 10 for Python, and test output is longer.

## Run it yourself

```bash
export ANTHROPIC_API_KEY=...
uv run issue-to-repro backtest run --dataset datasets/ufo.jsonl \
  --source workspace/_sources/ufo --out results/ufo.jsonl
```

The checkout needs Node only to be downloadable: the tool installs the Node LTS of the issue's era
(or the version the project pins) into `NODE_INSTALL_DIR`, then the project's own lockfile.
