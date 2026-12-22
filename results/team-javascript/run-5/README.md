# Backtest: JavaScript and TypeScript, run 5 (50 new issues, 7 repositories)

Run 5 measures the rules added after run 4 on 50 issues the team had never seen (seed 41). Most
come from the squash-merged fixes the dataset builder now follows, and three repositories are new:
pmndrs/zustand, tj/commander.js and date-fns/date-fns. No repository has more than 15 issues in
the sample. The team is the same: every agent on Claude Opus 5.5. A test counts as **verified**
only when it fails on the code before the fix and passes once the maintainers' real fix is
applied.

**18 of 20 claimed tests are confirmed by the real fix (90%, 95% CI 70% to 97%).** Over runs 3 to
5, 76 of 83 (92%, CI 84% to 96%). The trust bar (95%) is not met yet on JavaScript.

> **Corrected after run 10:** 17 of 20. zod#3512 imports vitest, but zod's own test command at
> that commit is ts-jest, where the file does not load with or without the fix
> ([recheck](../recheck-test-env/README.md)).

| | Run 4 | Run 5 |
|---|---|---|
| Issues (new to the team each time) | 50 | 50 |
| Installed and ran a test with no config | 45 | 43 |
| Triaged as a bug | 36 | 29 |
| Tests claimed | 31 | 20 |
| Confirmed by the real fix | 27 of 31 (87%) | 18 of 20 (90%) |
| Bugs ending with a verified test | 27 of 36 (75%) | 18 of 29 (62%) |
| Reports useful when no test was claimed (bar 4) | 14 of 14 | 23 of 23 |
| API cost, median per issue | $0.32 | $0.38 (p90 $0.74) |
| Model time, median per issue | 4.3 min | 5.2 min (p90 9.7) |
| Model time, median per bug | 5.0 min | 6.5 min |
| Reproducer calls, median per bug | 6 | 8 |

| Repository | Issues | Installed | Bugs | Claimed | Confirmed |
|---|---|---|---|---|---|
| colinhacks/zod | 15 | 11 | 9 | 7 | 7 |
| iamkun/dayjs | 12 | 12 | 8 | 8 | 7 |
| pmndrs/zustand | 9 | 8 | 4 | 1 | 1 |
| remeda/remeda | 7 | 7 | 3 | 3 | 2 |
| immerjs/immer | 5 | 5 | 5 | 1 | 1 |
| tj/commander.js | 1 | 0 | | | |
| date-fns/date-fns | 1 | 0 | | | |

Rows for every case are in this folder; checkout paths are replaced with `<checkout>`.

## The two misses

- **dayjs#2248: a comparison of two formatted strings.** The issue: on a zero-offset time zone,
  `locale()` shifts the time. The test compared `x.locale('en').format()` with `x.format()`. The
  maintainers' fix gets the time right but changes how the offset prints (`Z` becomes `+00:00`),
  so the strings still differ. The time the issue is about would have matched. The reviewer now
  treats a comparison of two formatted strings as pinned output when the values are what the
  issue is about.
- **remeda#373: documentation the maintainers changed instead of the code.** The issue asks for
  the lazy version of `compact` that the documentation promised; the test asserted laziness. The
  maintainers deprecated `compact` and changed only its comments. No code test can pass on that
  fix; the case is counted as a miss all the same.

## What else this run showed

- **Type errors that ts-jest reports read as "invalid" (runner, fixed after the run).** In immer,
  ts-jest type-checks a test before running it, so a type-level test fails to load instead of
  failing. The reproducer wrote correct tests for immer#512, #785 and #839 and the runner called
  them invalid, so it gave up. A suite that fails to load only because of type errors located in
  the test file itself now counts as failed (a missing module or a syntax error still does not).
  Run again with this change, all three tests fail before the fix and pass after it. They are
  not counted above; with them, 21 of 29 bugs (72%) would end with a verified test.
- **The rule on existing tests was too strong (fixed after the run).** After run 4, the
  reproducer gave up when an existing test pinned the behaviour. Here that stopped zod#5390 and
  zod#2960, which the maintainers fixed by changing those very tests. The rule now applies only
  when the issue itself does not show that case; zod#4872 (run 4), where the reproducer had
  picked the input itself, is still covered.
- **Fewer bugs in the sample.** 14 of the 43 installed issues were triaged as feature requests or
  questions; their fixes are mostly "feat:" commits (new functions, options and middleware), which
  squash-merged pull requests bring into the dataset. The new triage rule did not mislabel a fix
  the maintainers called a bug fix, apart from borderline dayjs#620 and zod#1854.
- **zustand** is new and harder: three of its four bugs need an older TypeScript, an external
  sandbox link or a pattern that already works on the checkout.
- **Setup (bar 3): 43 of 50 installed.** Four of the newest zod issues hit the nub package
  manager as before; date-fns#2307 needs a package that was removed from the registry;
  commander.js tests with `node:test`, which the runner does not drive yet (it is now recorded as
  a setup error instead of stopping the run); one zustand checkout failed to install.
- **Cost and time (bar 5): $0.38 and 5.2 minutes of model time per issue at the median**, above
  the 5 minute bar. Bugs took longer than in run 4 (6.5 against 5.0 minutes): eight reproducer
  calls instead of six, partly the new check of existing tests and partly three immer cases that
  went three rounds against the runner problem above.
