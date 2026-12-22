# Backtest: JavaScript and TypeScript, run 10 (50 new issues)

Run 10 repeats run 9's measurement on 50 issues the team had not seen: 18 from jotai, 15 from zod,
12 from luxon, and the last unseen issues from dayjs (3) and valtio (2) (seed 60). It is the first
run with the near-copy check (#33) and the rule that a crash in ordinary documented use is tested
by its result (#34). Every agent runs on Claude Opus 5.5. A test counts as **verified** only when
it fails on the code before the fix and passes once the maintainers' real fix is applied.

**23 of 29 claimed tests are confirmed by the real fix (79%, 95% CI 62% to 90%), at 2.7 minutes
and $0.23 per issue at the median.** The run first scored 25; an AI-assisted review then found two tests
that passed only because the sandbox did not run them the way the project does
([below](#ai-assisted-review)), and the sandbox now does. Four other misses are cases where the
maintainers' fix did less than, or something other than, what the reporter asked
([below](#the-four-misses)). Over runs 7 to 10, 100 of 108 (93%, CI 86% to 96%); over runs 3 to
10, 196 of 218 (90%, CI 85% to 93%), after the [recheck](../recheck-test-env/README.md) of earlier
runs. No confirmed test nearly copies the maintainers' own test.

| | Run 9 | Run 10 |
|---|---|---|
| Issues (new to the team each time) | 50 | 50 |
| Installed and ran a test with no config | 50 | 49 |
| Triaged as a bug | 36 | 37 |
| Tests claimed | 29 | 29 |
| Confirmed by the real fix | 28 of 29 (97%) | 23 of 29 (79%) |
| Near-copies of the maintainers' test | 1 (left out) | 0 |
| Bugs ending with a verified test | 28 of 36 (78%) | 23 of 37 (62%) |
| Reports useful when no test was claimed (bar 4) | 20 of 20 | 20 of 20 |
| API cost, median per issue | $0.26 (p90 $0.41) | $0.23 (p90 $0.54) |
| Model time, median per issue | 3.2 min (p90 5.4) | 2.7 min (p90 7.5) |
| Model time, median per bug | 3.4 min | 3.2 min |
| Reproducer calls, median per bug | 3 | 3 |

| Repository | Issues | Installed | Bugs | Claimed | Confirmed |
|---|---|---|---|---|---|
| colinhacks/zod | 15 | 15 | 10 | 10 | 9 |
| pmndrs/jotai | 18 | 18 | 14 | 8 | 6 |
| moment/luxon | 12 | 11 | 8 | 7 | 5 |
| iamkun/dayjs | 3 | 3 | 3 | 3 | 2 |
| pmndrs/valtio | 2 | 2 | 2 | 1 | 1 |

Rows for every case are in this folder, with `copied_share` and `near_copy` on each confirmed test;
checkout paths are replaced with `<checkout>`. luxon#398 could not be installed: its dependencies
include a GitHub tarball the install cannot fetch, as with the oldest luxon commits before.

## The four misses

In each, the test fails on the code before the fix as it should, and the maintainers' fix does
not make it pass because the fix settles less than, or differently from, what the reporter asked.

- **dayjs#1521:** the reporter lists four wrong outputs for `duration('PT3M39.096S')`, including
  `NaN` hours and fractional seconds in `ss`. The fix (#1611) only sets missing components to 0
  instead of NaN; fractional seconds still print, so a test of the reporter's expected output
  cannot pass.
- **luxon#907:** the reporter reads the end of `1988-04-15T09/15` as 15:00. The maintainers' fix
  (#1720) reads a bare number after the slash as a day, so the end is 15 April at midnight,
  before the start, and the interval is invalid. Their own tests use `T09/17` for "end just day".
- **jotai#939:** the reporter's component suspends on load with `atomWithMutation`. The commit
  that closed the issue (#1473) moved the urql helpers onto a new package, and its own test still
  shows the fallback before the first mutation, so the behaviour the reporter reported is
  unchanged.
- **jotai#1151:** the fix (#1154) lets a normal atom update during a transition; the maintainers'
  test does that with a promise that never resolves. The team's test re-renders during a
  transition on an async atom that does resolve, and the fallback still appears with the fix.

None of these is a test a maintainer would call wrong as a reading of the issue, but each would
have to be rewritten to the maintainers' choice before committing, so they count as misses.

## Bugs without a verified test (14 of 37)

- **The four misses above, and luxon#665 and zod#3246 ([AI-assisted review](#ai-assisted-review)).**
- **Not reproduced (3): jotai#71, jotai#127, jotai#1156.** The reported errors did not occur on
  the checkout from the issue's description; the reports name the code and what the reporter
  would need to add.
- **Withdrawn after three reviews (3).** jotai#949 crashes while `jotai/utils` is being loaded;
  the reviewer asked for the reporter's static import, which makes the whole test file fail to
  load rather than fail. jotai#1373 removes `window.addEventListener`, which React's own
  development build also needs. luxon#714 needs full ICU data for `es-ES`, which the test Node
  build lacks.
- **Too little to go on (2): jotai#877, valtio#460.** No atom definitions or steps in the issue.

Each of these, and each issue triaged as a feature request or question, has a report naming the
code involved and, for a possible bug, what is missing. All 20 pass the automatic check (the one
usage question, luxon#649, is answered from the docs; the check now accepts that, #35).

## AI-assisted review

This review was written with AI assistance (Claude), not by a person checking each test by hand. No human review has been done yet.

The same 20 confirmed tests the model's spot check judged were reviewed, each run on the
code before the fix and with the real fix, and each suggested edit tested the same way. **16 are
correct as written, 3 need a small edit and 1 is wrong** (80% correct as written). The model's
check had found 17 correct, 3 needing a minor edit and none wrong, and missed all four of these:

- **Wrong: luxon#665.** The test sets `process.env.TZ` to Europe/London, which has no effect
  inside Jest. luxon's own test script runs in New York time, where the test still fails with the
  real fix. The edit mocks `Date.prototype.getTimezoneOffset` to return 0 and checks that
  `toISO()` ends in `+00:00` or `Z`.
- **Small edit: zod#3246.** The test imports from vitest, but zod's `npm test` at that commit is
  ts-jest, where the file crashes even with the fix. The edit imports `test` from
  `@jest/globals` and checks the type with zod's own `util.assertEqual`.
- **Small edit: zod#5842.** The try/catch accepts any error, so the test still passed when
  `merge()` was broken to crash every time. The edit is `expect(() => A.merge(B)).toThrow(/refinements/)`.
- **Small edit: dayjs#1061.** The test also accepts a Dayjs object, so it still passed when
  `max([])` returned the current time. The edit is `expect(dayjs.max([])).toBe(null)`, and the
  same for `min`.

zod#6193, which the model had marked for a minor edit, is correct: accepting either
`additionalItems: false` or `maxItems` is fair, since both close the tuple.

### What changed (#36)

- **Tests run the way the project runs them.** The sandbox reads the `test` script (following
  `npm run` and `yarn` calls) and runs the framework it calls, with its `--config` file, in the
  time zone its scripts, CI or Dockerfile set. A test that imports vitest where the project runs
  jest is rejected with a note to import from `@jest/globals`.
- **Date and time tests run in a second zone.** A test that uses dates or times also runs in
  the project's other zones or America/New_York; a different result there makes it flaky, not a
  reproduction, and the fix check counts it the same way.
- **No catch-all errors.** The reproducer and reviewer rules forbid a bare `toThrow()`, a catch
  that passes on any error, or an `instanceof Error ||` alternative; the sandbox adds a note when it
  sees one. Where the reporter would take either a value or an error, the test asserts the value
  the project's own tests give for similar input.

Rerun with these changes, all four flagged cases and six of the 16 correct ones (luxon#728, #1058,
#1224, zod#1673, #6193, dayjs#601) were claimed and confirmed again, 10 of 10. The four new tests
are the reviewer's edits in substance: luxon#665 mocks the offset, zod#3246 uses `@jest/globals`
and `util.assertEqual`, zod#5842 requires the refinements message, and dayjs#1061 asserts a falsy
result. The last two fail when the fix is broken the way the review broke it. Rows are in
[`rerun-test-env.jsonl`](rerun-test-env.jsonl). The [recheck](../recheck-test-env/README.md) of
95 earlier confirmed luxon, dayjs and zod tests found two more that no longer hold (zod#3512 in run
5, dayjs#926 in run 6).

## Spot check (model)

A separate agent judged the same 20 as a maintainer would: 17 correct as written, 3 minor edits
(zod#5842, zod#6193, dayjs#1061), 0 wrong. On this run it was more lenient than the AI-assisted review.
The verdicts are in [`spot-check/`](spot-check/).
