# Backtest: JavaScript and TypeScript, runs 2 and 3 (100 new issues)

[Run 1](../README.md) found where the team and the runner went wrong on JavaScript. The fixes below
went in, and the team ran on 50 issues it had never seen (run 2, seed 23), then on 50 more with
every fix in place (run 3, seed 31). The team is the same as in run 1: every agent on Claude Opus
5.5. A test counts as **verified** only when it fails on the code before the fix and passes once
the maintainers' real fix is applied.

**Run 3: 31 of 32 claimed tests are confirmed by the real fix (97%, 95% CI 84% to 99%).** A separate
review of 20 of them found 18 committable as written, 2 needing a small edit and none wrong.

| | Run 1 | Run 2 | Run 3 |
|---|---|---|---|
| Issues (new to the team each time) | 50 | 50 | 50 |
| Installed and ran a test with no config | 50 | 50 | 48 |
| Triaged as a bug | 37 | 42 | 41 |
| Tests claimed | 37 | 40 | 32 |
| Confirmed by the real fix | 34 of 37 (92%) | 35 of 39 (90%) | 31 of 32 (97%) |
| Issues ending with a verified test | 34 | 35 | 31 |
| Reports useful when no test was claimed (bar 4) | 13 of 13 | 10 of 10 | 15 of 16 |
| API cost, median per issue | $0.38 | $0.32 | $0.32 |
| Model time, median per issue | 5.1 min | 4.4 min | 4.4 min |
| Reproducer calls, median per bug | 7 | 6 | 5 |

Run 1's 34 includes remeda#719, which passes once the fix check installs the fix's own dependency
change (below). Run 2's 39 leaves out immer#502, whose fix commit does not build. Rows for every
case are in [`../run-2/`](../run-2/) and in this folder, in the same format as run 1.

| Run 3 repository | Issues | Bugs | Claimed | Confirmed |
|---|---|---|---|---|
| colinhacks/zod | 22 | 17 | 13 | 12 |
| iamkun/dayjs | 10 | 8 | 5 | 5 |
| immerjs/immer | 10 | 10 | 8 | 8 |
| remeda/remeda | 6 | 4 | 4 | 4 |
| jquense/yup | 2 | 2 | 2 | 2 |

The run 3 sample is 50 issues drawn at random from the 133 that runs 1 and 2 did not use, so h3 and
ufo, whose datasets were used up, are not in it.

## What changed, and why

Before run 2:

- **The fix check installs a fix's own dependency changes.** remeda#719's fix bumps `type-fest`;
  the check now applies a fix's manifest and lockfile changes, reinstalls, runs the test, then
  restores the base.
- **A crash test asserts only that the crash is gone**, not the value the reporter hoped for
  (immer#628 in run 1).
- **The reproducer's task shows an existing test's imports**, picked by the words of the issue, so
  it does not have to search for the project's conventions. Reproducer calls fell from 7 to 5.
- **Node of the commit's era is now the patch release out at the time**, and Node 12 is in the list
  (dayjs#779's Babel 7.8 breaks on newer Node 12 and 14). Installs time out after 15 minutes
  (remeda#403's `npm ci` hung).

Before run 3:

- **Type-level tests are checked with the project's `tsc`.** Vitest's `expectTypeOf` does nothing at
  runtime, and on zod#4840 vitest's own typecheck mode reported a file as passing while `tsc`
  found the asserted error in it, so the reproducer gave up. A test file with type assertions is
  now also checked with `tsc` (the nearest tsconfig, only that file), and a type error inside it
  fails the test. With this, zod#4840's own test fails before the fix and passes after it. Run 3
  had 4 type-level tests, all confirmed.
- **No verdict when the fix commit itself does not build.** immer#502's fix imports a module its
  own tree lacks, so no test loads on it. When the team's test cannot load on the fix, an existing
  project test beside it is run on the fix and on the base; if only the base loads it, the case
  gets no verdict instead of a miss.

While scoring run 3:

- **Files the fix deletes are removed** instead of failing the fix check (zod#414, remeda#593 had
  stopped the scorer; both were then scored as normal).
- **A test the team withdrew is not a claim.** On dayjs#1105 the reproducer ran a diagnostic under
  the test's file name, saw it fail, then gave up; on zod#6302 the reviewer rejected the last
  verified test and the reproducer gave up. The team reports neither as reproduced to a
  maintainer, but the scorer had counted both. Both are now recorded as `withdrawn`. Runs 1 and 2
  had no such cases.

After run 3 (not yet measured on new issues):

- **A crash test checks for that crash, not for no error at all.** zod#5675, the one miss in run 3,
  asserted that nothing is thrown; the maintainers replaced the stack overflow with a clear error.
- **A type-level test that fails only in vitest's typecheck mode is a failure.** On zod#5678,
  #2200 and #6524 the reproducer wrote a type test that failed the type check but passed at
  runtime, as a type test does, so the run read as "partial" and the reproducer gave up. The
  runner now leaves out a runtime pass whose type-only twin failed. zod#5678's last test then
  fails before the fix and passes after it; the other two still fail on the fix.
- **Each report location is a bare path.** remeda#419's report appended an explanation to its one
  location, so the automatic check did not read it as code.

## What went wrong

- **Run 3 missed one test (zod#5675)**, described above.
- **Run 2 missed four.** zod#1046 tested runtime behaviour for a complaint about an inferred type,
  and the fix changed only types (the `tsc` check and the type rule came after). yup#1146's type
  test kept the reporter's compiler flags, under which the fixed code still errors. dayjs#779
  tested an instance method where the maintainers added a global one. h3#1661's stand-in for a
  failing load (one that never settles) does not match the fix, which retries on rejection.
- **Two zod checkouts did not install (zod#6565, #6641).** The newest zod pins a package manager
  called nub, and pnpm cannot install its lockfile. So 48 of 50 installed, 96% against the 90%
  bar.
- **Reach was lower in run 3**: 31 of 41 bugs (76%) against 35 of 42 in run 2. Five tests could
  not be made to load or fail for the right reason (immer#494 and #596, zod#2200, #5678 and
  #6524; the three zod cases are the typecheck-mode problem above), and two cases were withdrawn. Per issue it is 31 of 50 (62%), above the 60% bar.
- **Run notes.** In run 2, the first 20 cases ran with the newest patch of their era's Node, before
  the patch-of-the-time change; dayjs#779 was set up again and rerun after its install failed. In
  run 3, while freeing disk space, the git metadata of several checkouts was pruned while the
  agents had their history hidden; it was rebuilt at each case's base commit before scoring. The
  agents never see git history, so this did not change what they did.

## Spot check

A separate agent judged a random 20 of run 3's 31 confirmed tests as a maintainer would, with the
issue, the test, the maintainers' fix and their own test changes in front of it: 18 "correct",
2 "minor edit", 0 "wrong". zod#5593 checks only that `encode` no longer throws where the issue
also gives the expected output, and zod#6397 excludes one error message where a plain "does not
throw" would also catch other breakage. Both point the same way as the crash rule after zod#5675:
check for the reported failure itself. The verdicts are in [`spot-check/`](spot-check/). This is
a model's review, not a human's.

## Cost and time

Estimated as for run 1 ([method](../README.md#cost-and-time)); per-case rows are in
[`cost-estimate.jsonl`](cost-estimate.jsonl).

| | Median | 90th percentile | Most expensive issue |
|---|---|---|---|
| API cost, default team | $0.32 | $0.60 | $1.35 |
| Model time, default team | 4.4 min | 8.0 min | |

Three runs of a confirmed test took 8.2 s at the median (23 s at most, zod with its `tsc` check),
and run 1 measured a 19 s median install. So the median issue takes about 4.9 minutes end to end,
under the 5-minute bar.
