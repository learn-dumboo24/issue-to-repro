# Backtest: JavaScript and TypeScript, run 10 (50 new issues)

Run 10 repeats run 9's measurement on 50 issues the team had not seen: 18 from jotai, 15 from zod,
12 from luxon, and the last unseen issues from dayjs (3) and valtio (2) (seed 60). It is the first
run with the near-copy check (#33) and the rule that a crash in ordinary documented use is tested
by its result (#34). Every agent runs on Claude Opus 5.5. A test counts as **verified** only when
it fails on the code before the fix and passes once the maintainers' real fix is applied.

**25 of 29 claimed tests are confirmed by the real fix (86%, 95% CI 69% to 95%), at 2.7 minutes
and $0.23 per issue at the median.** All four misses are cases where the maintainers' fix did less
than, or something other than, what the reporter asked for, and the test followed the reporter
([below](#the-four-misses)). Over runs 7 to 10, 102 of 108 (94%, CI 88% to 97%); over runs 3 to
10, 200 of 218 (92%, CI 87% to 95%). No confirmed test nearly copies the maintainers' own test.

| | Run 9 | Run 10 |
|---|---|---|
| Issues (new to the team each time) | 50 | 50 |
| Installed and ran a test with no config | 50 | 49 |
| Triaged as a bug | 36 | 37 |
| Tests claimed | 29 | 29 |
| Confirmed by the real fix | 28 of 29 (97%) | 25 of 29 (86%) |
| Near-copies of the maintainers' test | 1 (left out) | 0 |
| Bugs ending with a verified test | 28 of 36 (78%) | 25 of 37 (68%) |
| Reports useful when no test was claimed (bar 4) | 20 of 20 | 20 of 20 |
| API cost, median per issue | $0.26 (p90 $0.41) | $0.23 (p90 $0.54) |
| Model time, median per issue | 3.2 min (p90 5.4) | 2.7 min (p90 7.5) |
| Model time, median per bug | 3.4 min | 3.2 min |
| Reproducer calls, median per bug | 3 | 3 |

| Repository | Issues | Installed | Bugs | Claimed | Confirmed |
|---|---|---|---|---|---|
| colinhacks/zod | 15 | 15 | 10 | 10 | 10 |
| pmndrs/jotai | 18 | 18 | 14 | 8 | 6 |
| moment/luxon | 12 | 11 | 8 | 7 | 6 |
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

## Bugs without a verified test (12 of 37)

- **The four misses above.**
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

## Spot check

A separate agent judged a random 20 of the 25 confirmed tests as a maintainer would, with the
issue, the test, the maintainers' fix and their own test changes in front of it. **17 were correct
as written, 3 needed a minor edit, and 0 were wrong.** A human review of the same 20 is next.

- **Two tests allow more than one fix where the maintainers chose one (zod#5842, zod#6193).** The
  rules ask for a test any correct fix passes, so these accept either throwing or keeping the
  refinement, and either `additionalItems: false` or `maxItems`. A maintainer committing the test
  would pin the behaviour they chose.
- **One test accepts an outcome the issue does not ask for (dayjs#1061).** It allows a Dayjs
  object as well as a falsy value or an error for `dayjs.max([])`.

The verdicts are in [`spot-check/`](spot-check/).
