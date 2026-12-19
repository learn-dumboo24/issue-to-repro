# Backtest: JavaScript and TypeScript, run 9 (50 new issues)

Run 9 repeats run 8's measurement on 50 issues the team had not seen: 15 from zod, jotai and luxon,
and the last 5 unseen valtio issues (seed 59). It is the first run with the package-build fix
(#29) and the hang-and-leak rule (#27). Every agent runs on Claude Opus 5.5. A test counts as
**verified** only when it fails on the code before the fix and passes once the maintainers' real
fix is applied.

**29 of 30 claimed tests are confirmed by the real fix (97%, 95% CI 83% to 99%), at 3.2 minutes
and $0.26 per issue at the median.** Over runs 7 to 9, 78 of 80 (98%, CI 91% to 99%); over runs
6 to 9, 100 of 107 (93%, CI 87% to 97%); over runs 3 to 9, 176 of 190 (93%, CI 88% to 96%).

| | Run 8 | Run 9 |
|---|---|---|
| Issues (new to the team each time) | 50 | 50 |
| Installed and ran a test with no config | 50 | 50 |
| Triaged as a bug | 40 | 37 |
| Tests claimed | 28 | 30 |
| Confirmed by the real fix | 28 of 28 (100%) | 29 of 30 (97%) |
| Bugs ending with a verified test | 28 of 40 (70%) | 29 of 37 (78%) |
| Reports useful when no test was claimed (bar 4) | 22 of 22 | 20 of 20 |
| API cost, median per issue | $0.22 (p90 $0.70) | $0.26 (p90 $0.41) |
| Model time, median per issue | 2.9 min (p90 8.7) | 3.2 min (p90 5.4) |
| Model time, median per bug | 3.8 min | 3.4 min |
| Reproducer calls, median per bug | 4 | 3 |

| Repository | Issues | Installed | Bugs | Claimed | Confirmed |
|---|---|---|---|---|---|
| moment/luxon | 15 | 15 | 13 | 13 | 13 |
| colinhacks/zod | 15 | 15 | 10 | 8 | 8 |
| pmndrs/jotai | 15 | 15 | 10 | 6 | 5 |
| pmndrs/valtio | 5 | 5 | 4 | 3 | 3 |

Rows for every case are in this folder; checkout paths are replaced with `<checkout>`.

## The one miss: jotai#1937

The issue reports that updating an async `atomWithDefault` shows the Suspense fallback again. The
test uses the reporter's updater, `setTestAtom((prev) => ({ ...prev, field1: prev.field1 + 1 }))`,
and fails before the fix as it should. The maintainers' fix (#1939, titled "breaking(utils):
predictable atomWithDefault") changed the API: the updater now receives the pending promise, not
the resolved value, and their own tests were rewritten to `set((p) => p.then(...))`. The test,
written against the old API, cannot pass on the new one. A maintainer would rewrite it the same
way they rewrote their own tests.

## Bugs without a verified test (8 of 37)

- **jotai#1937:** the miss above.
- **Intended restriction (1): jotai#521.** The reported refresh sets a derived atom from inside
  its own write, which the store forbids on purpose ("no atom init"). The reviewer rejected all
  three versions of the test for asserting behaviour the source restricts by design.
- **Not reproduced (2): jotai#1110, jotai#1481.** The path loss in `atomWithHash` did not happen
  under jsdom, and the reported infinite loop has no runnable example.
- **Type tests under ts-jest (2): jotai#990, zod#1406.** Both bugs are in type definitions, and
  both tests fail type-checking on the code before the fix as they should. But ts-jest reports a
  type error as "Test suite failed to run" with no tests, which the sandbox counts as an invalid
  run, not a failure. Counting a ts-jest type error inside the test file as the test failing
  would likely have recovered both.
- **Which side to fix is open (1): zod#5087.** `schema.type` is declared but undefined at runtime;
  the reporter accepts either fixing the type or setting the value, and the reviewer would not
  let the test pick one.
- **Needs the reporter's build (1): valtio#299.** The reporter's snippet runs through the macro
  without the crash; the crash needs whatever their vite build passes to the macro, which the
  issue does not show.

Each of these, and each issue triaged as a feature request, has a report naming the code
involved, what was tried and what a maintainer would need to settle it. All 20 were rated useful.

## Spot check

A separate agent judged a random 20 of the 29 confirmed tests as a maintainer would, with the
issue, the test, the maintainers' fix and their own test changes in front of it. **18 were correct
as written, 2 needed a minor edit, and 0 were wrong** (run 8: 16, 4 and 0).

- **Two crash tests check that the old error is gone instead of checking the right result
  (jotai#297, zod#1001).** Both reproduce the bug, but `not.toThrow(TypeError)` would also pass if
  the code wrongly succeeded or threw a different error. A maintainer would assert the outcome:
  the rendered value for jotai#297, a `ZodError` for zod#1001.

The verdicts are in [`spot-check/`](spot-check/). This is a model's review, not a human's.

## Setup

All 50 issues installed with no config, including all 15 zod issues; zod's earlier pin of the
`nub` package manager does not affect these commits.
