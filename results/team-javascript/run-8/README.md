# Backtest: JavaScript and TypeScript, run 8 (50 new issues, 5 new repositories)

Run 8 measures trust and time together on 50 issues from five repositories the team had never
worked on: luxon, jotai, valtio, immutable-js and redux (seed 53, at most 15 per repository). It
is the first run with the reproducer starting from what the triager read. Every agent runs on
Claude Opus 5.5. A test counts as **verified** only when it fails on the code before the fix and
passes once the maintainers' real fix is applied.

**28 of 28 claimed tests are confirmed by the real fix (100%, 95% CI 88% to 100%), at 2.9 minutes
and $0.22 per issue at the median.** Over runs 7 and 8, 49 of 50 (98%, CI 90% to 100%); over runs
6 to 8, 71 of 77 (92%, CI 84% to 96%); over runs 3 to 8, 147 of 160 (92%, CI 87% to 95%).

| | Run 7 | Run 8 |
|---|---|---|
| Issues (new to the team each time) | 47 | 50 |
| Repositories new to the team | 0 | 5 |
| Installed and ran a test with no config | 45 | 50 |
| Triaged as a bug | 33 | 40 |
| Tests claimed | 22 | 28 |
| Confirmed by the real fix | 21 of 22 (95%) | 28 of 28 (100%) |
| Bugs ending with a verified test | 21 of 33 (64%) | 28 of 40 (70%) |
| Reports useful when no test was claimed (bar 4) | 23 of 23 | 22 of 22 |
| API cost, median per issue | $0.46 (p90 $0.68) | $0.22 (p90 $0.70) |
| Model time, median per issue | 5.8 min (p90 8.6) | 2.9 min (p90 8.7) |
| Model time, median per bug | 6.4 min | 3.8 min |
| Reproducer calls, median per bug | 8 | 4 |

| Repository | Issues | Installed | Bugs | Claimed | Confirmed |
|---|---|---|---|---|---|
| moment/luxon | 15 | 15 | 13 | 12 | 12 |
| pmndrs/jotai | 15 | 15 | 12 | 7 | 7 |
| pmndrs/valtio | 10 | 10 | 8 | 7 | 7 |
| immutable-js/immutable-js | 7 | 7 | 5 | 0 | |
| reduxjs/redux | 3 | 3 | 2 | 2 | 2 |

Rows for every case are in this folder; checkout paths are replaced with `<checkout>`.

## What changed during the run

- **immutable-js tests could not import the library (fixed, #24).** Test runs set `CI`, and
  immutable-js then maps `import ... from 'immutable'` to a built file that only its CI makes. The
  reproducer fell back to `../src/Immutable`, and the reviewer rejected that import three times,
  so all five immutable-js bugs ended without a claim. Test runs no longer set `CI`. Run again on
  the same seven issues with nothing else changed, **all five bugs end with a test the real fix
  confirms** (5 of 5, $0.19 and 2.5 minutes per issue at the median; rows in
  [`immutable-js-rerun/`](immutable-js-rerun/)). The table above keeps the first result; with the
  rerun, 33 of 33 claims are confirmed and 33 of 40 bugs (82%) end with a verified test.
- **The fix check left out declaration files (fixed, #25).** redux#3482 is a type bug fixed in
  `index.d.ts`. The dataset dropped `.d.ts` files from a fix, so the fix check ran the test without
  the fix and counted a miss. With the declaration file applied, the test passes 3 of 3 runs, and
  it is counted as confirmed above. 27 dataset rows in five repositories are corrected.
- **Time per issue is under the bar.** The reproducer now starts from the triager's search and
  read results, as estimated after run 7. A bug takes 3.8 minutes at the median, down from 6.4,
  and the reproducer makes 4 calls instead of 8.

## Bugs without a verified test (12 of 40)

- **immutable-js (5):** the import problem above.
- **Hangs and leaks (2): jotai#304 and jotai#1392.** A promise kept as an atom value and a
  StrictMode render loop. Written the way the reporter shows them, both tests run until the
  runner times out or runs out of memory, which counts as an error, not a reproduction. A test
  that counts renders or calls and fails past a limit would have reported them.
- **Not reproduced in the checkout (2): jotai#751 and jotai#1125.** One rendered without the loop,
  the other showed the reported extra render in 1 of 3 runs.
- **Not enough to go on (3):** jotai#110 (the reporter's app is not in the issue), luxon#1488 (no
  call or error named) and valtio#284 (slower with browser developer tools open).

Each of these 12 has a report naming what was tried and what a maintainer would need to settle
it, and every report was rated useful.

## Spot check

A separate agent judged a random 20 of the 33 confirmed tests (run 8 and the immutable-js rerun)
as a maintainer would, with the issue, the test, the maintainers' fix and their own test changes
in front of it. **16 were correct as written, 4 needed a minor edit, and 0 were wrong.** Run 3's
spot check found 19 of 20 correct as written.

- **Two tests check the inconsistency, not the value (immutable-js#2321, luxon#1068).** The
  reviewer, who sees the fix, would assert the exact result the maintainers chose. The reproducer
  writes these tests this way on purpose: before the fix it cannot know which result the
  maintainers will pick, and an earlier rule was added because tests that guessed failed on the
  real fix (zod#6395, run 4).
- **Two type tests carry setup the types do not need.** valtio#747 renders a component around an
  `expectTypeOf` check, and redux#3482 compiles the snippet with its own harness where the project
  has a type-test folder. The reproducer now keeps a type test to the types and the assertion.

The verdicts are in [`spot-check/`](spot-check/). This is a model's review, not a human's.

## Setup

All 50 issues installed with no config. Two valtio issues and one luxon issue needed a second
attempt because the machine running the backtest ran out of disk space while installing three
repositories at once; nothing in the projects themselves failed.
