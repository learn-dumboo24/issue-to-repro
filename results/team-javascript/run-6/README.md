# Backtest: JavaScript and TypeScript, run 6 (50 new issues, 7 repositories)

Run 6 measures the rules and runner fixes that came out of run 5 on 50 issues the team had never
seen (seed 43, at most 15 per repository). The team is the same: every agent on Claude Opus 5.5.
A test counts as **verified** only when it fails on the code before the fix and passes once the
maintainers' real fix is applied.

**22 of 27 claimed tests are confirmed by the real fix (81%, 95% CI 63% to 92%).** Over runs 3 to
6, 98 of 110 (89%, CI 82% to 94%). The trust bar (95%) is not met on JavaScript.

> **Corrected after run 10:** 21 of 27. On the code before the fix, dayjs#926's test passes in
> Pacific/Auckland, one of dayjs's own test zones, so it shows the bug only in some zones
> ([recheck](../recheck-test-env/README.md)).

Three of the five misses are dayjs issues where the maintainers' fix did not change the
reporter's own example: the test still fails on dayjs's current main branch, so the claim that
the bug exists is still true today. Counting those as right gives 25 of 27 (93%), but the
headline above stays the strict measure.

| | Run 5 | Run 6 |
|---|---|---|
| Issues (new to the team each time) | 50 | 50 |
| Installed and ran a test with no config | 43 | 45 |
| Triaged as a bug | 29 | 32 |
| Tests claimed | 20 | 27 |
| Confirmed by the real fix | 18 of 20 (90%) | 22 of 27 (81%) |
| Bugs ending with a verified test | 18 of 29 (62%) | 22 of 32 (69%) |
| Reports useful when no test was claimed (bar 4) | 23 of 23 | 18 of 18 |
| API cost, median per issue | $0.38 | $0.38 (p90 $0.66) |
| Model time, median per issue | 5.2 min | 5.0 min (p90 8.6) |
| Model time, median per bug | 6.5 min | 6.4 min |
| Reproducer calls, median per bug | 8 | 8 |

| Repository | Issues | Installed | Bugs | Claimed | Confirmed |
|---|---|---|---|---|---|
| iamkun/dayjs | 15 | 15 | 14 | 14 | 11 |
| colinhacks/zod | 15 | 12 | 8 | 6 | 4 |
| pmndrs/zustand | 8 | 8 | 6 | 4 | 4 |
| remeda/remeda | 6 | 6 | 2 | 1 | 1 |
| tj/commander.js | 3 | 2 | 1 | 1 | 1 |
| immerjs/immer | 2 | 2 | 1 | 1 | 1 |
| date-fns/date-fns | 1 | 0 | | | |

Rows for every case are in this folder; checkout paths are replaced with `<checkout>`.

## The five misses

Fix did not change the reporter's example (the test still fails on dayjs main today):

- **dayjs#1533 and dayjs#1569: strict parsing of `X` and `x` timestamps.** Both tests use the
  reporter's own inputs, such as `dayjs('/Date(1623787200)/', '/[Date](X)/', true)`. The linked
  fixes made a bare `X` or `x` format parse in strict mode, but not one with text around it, which
  is what both reporters show.
- **dayjs#1238: `dayjs('1993-51-11').isValid()` returns true.** The pull request that closed the
  issue fixed a strict-mode parsing bug instead. Without strict mode dayjs still accepts the
  overflowing month.

The test pinned one form of the fix and the maintainers chose another:

- **zod#5143: `toJSONSchema` with the `openapi-3.0` target writes a tuple's `items` as an
  array.** The reporter asked for a single schema, as OpenAPI 3.0 requires, and the test asserted
  that `items` is not an array. The maintainers kept the array and added `minItems` and
  `maxItems`.
- **zod#5350: `minimum` and `maximum` are typed as numbers but hold a `Date`.** The test asserted
  that the types include `Date`, as the reporter suggested. The maintainers changed the runtime
  value to a number instead. The reproducer and reviewer now give up when a type and its runtime
  value disagree and nothing in the issue, the docs or the existing tests says which side is
  wrong.

## What else this run showed

- **More bugs reached a verified test: 22 of 32 (69%)**, up from 62%, with the ts-jest change
  from run 5 in place.
- **An install that timed out stopped the batch (runner, fixed after the run).** dayjs#2398 took
  longer than 15 minutes to install, and the exception ended preparation for the cases after it.
  A timeout is now recorded as a setup error for that case and preparation goes on. Both cases
  were prepared again and run.
- **Setup (bar 3): 45 of 50 installed.** Three zod issues hit the lockfile and nub package
  manager problems seen before, date-fns#1618 failed to install with yarn,
  and commander.js#2651 tests with `node:test`.
- **Cost and time (bar 5): $0.38 and 5.0 minutes of model time per issue at the median**, right
  at the 5 minute bar. The reproducer takes 5.2 of the 6.4 minutes a bug needs.
