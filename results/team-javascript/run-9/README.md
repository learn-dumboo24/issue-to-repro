# Backtest: JavaScript and TypeScript, run 9 (50 new issues)

Run 9 repeats run 8's measurement on 50 issues the team had not seen: 15 from zod, jotai and luxon,
and the last 5 unseen valtio issues (seed 59). It is the first run with the package-build fix
(#29) and the hang-and-leak rule (#27). Every agent runs on Claude Opus 5.5. A test counts as
**verified** only when it fails on the code before the fix and passes once the maintainers' real
fix is applied.

**28 of 29 claimed tests are confirmed by the real fix (97%, 95% CI 83% to 99%), at 3.2 minutes
and $0.26 per issue at the median.** Over runs 7 to 9, 77 of 79 (97%, CI 91% to 99%); over runs
6 to 9, 99 of 106 (93%, CI 87% to 97%); over runs 3 to 9, 175 of 189 (93%, CI 88% to 96%).
These counts leave out jotai#2168, whose test nearly copies the maintainers' own test and may be
recalled rather than worked out from the issue ([below](#left-out-jotai2168)); with it, 29 of 30.
An AI-assisted review of 20 of the confirmed tests found 18 correct as written, 2 needing a small
edit and 0 wrong ([review](#ai-assisted-review)).

Cost and time are medians over all 50 issues.

| | Run 8 | Run 9 |
|---|---|---|
| Issues (new to the team each time) | 50 | 50 |
| Installed and ran a test with no config | 50 | 50 |
| Triaged as a bug | 40 | 36 |
| Tests claimed | 28 | 29 |
| Confirmed by the real fix | 28 of 28 (100%) | 28 of 29 (97%) |
| Bugs ending with a verified test | 28 of 40 (70%) | 28 of 36 (78%) |
| Reports useful when no test was claimed (bar 4) | 22 of 22 | 20 of 20 |
| API cost, median per issue | $0.22 (p90 $0.70) | $0.26 (p90 $0.41) |
| Model time, median per issue | 2.9 min (p90 8.7) | 3.2 min (p90 5.4) |
| Model time, median per bug | 3.8 min | 3.4 min |
| Reproducer calls, median per bug | 4 | 3 |

| Repository | Issues | Installed | Bugs | Claimed | Confirmed |
|---|---|---|---|---|---|
| moment/luxon | 15 | 15 | 13 | 13 | 13 |
| colinhacks/zod | 15 | 15 | 10 | 8 | 8 |
| pmndrs/jotai | 15 | 15 | 10 | 6 | 5 (4 counted) |
| pmndrs/valtio | 5 | 5 | 4 | 3 | 3 |

The repository table counts all 50 issues; the totals above leave out jotai#2168. Rows for every
case are in this folder, with `copied_share` and `near_copy` on each confirmed test; checkout paths
are replaced with `<checkout>`.

## Left out: jotai#2168

The issue says a derived atom is recomputed when its value did not change, with no code and no
details. The team's test matches the maintainers' own test (added by the fix, so not in the
checkout the team saw) almost word for word, including its title, `(#2168)` and the variable
names `derived1Atom` and `derive2Fn`. Nothing in the issue leads to those, so the test was most
likely recalled from the model's training data. It is a correct test, but it says nothing about
whether the team can reproduce a bug it has never seen, so it is left out of the evidence.

The AI-assisted review spotted this. `issue-to-repro backtest overlap` now checks every confirmed
test for it: it measures how much of the test repeats, in runs of 12 or more tokens, code that
the fix commit added to the maintainers' tests and that the issue does not show. jotai#2168
scores 0.86 of its tokens and one unbroken run of 131. Of the other 280 confirmed tests from all
JavaScript runs and the Python backtest, none reaches the limits (0.6, or one run of 100): the
highest are 0.52 (zod#6397) and a run of 60 (jotai#114, the repository's usual counter
component). New backtests record the check on each confirmed test.

## The one miss: jotai#1937

The issue reports that updating an async `atomWithDefault` shows the Suspense fallback again. The
test uses the reporter's updater, `setTestAtom((prev) => ({ ...prev, field1: prev.field1 + 1 }))`,
and fails before the fix as it should. The maintainers' fix (#1939, titled "breaking(utils):
predictable atomWithDefault") changed the API: the updater now receives the pending promise, not
the resolved value, and their own tests were rewritten to `set((p) => p.then(...))`. The test,
written against the old API, cannot pass on the new one. A maintainer would rewrite it the same
way they rewrote their own tests.

## Bugs without a verified test (8 of 36)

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

## AI-assisted review

This review was written with AI assistance (Claude), not by a person checking each test by hand. No human review has been done yet.

The review covered the same random 20 confirmed tests that the spot check below judged, against the bug report, the maintainers'
fix and the maintainers' own tests. **18 are correct as written, 2 need a small edit, and 0 are
wrong.** All 20 test the reported bug. For the two edits the review ran the test on the code before the
fix, with the real fix, and with a deliberately wrong fix:

- **zod#1001:** the test still passed when zod was broken to accept every input. Asserting
  `.toThrow(z.ZodError)` instead of `.not.toThrow(TypeError)` fails before the fix, passes with
  it, and fails on the wrong fix. The crash-test rule (#32) now writes this assertion.
- **jotai#297:** the test still passed when only the error's wording changed. Asserting that
  `actionError` is null and that the page shows `count: 2` fixes it; StrictMode can go, but
  Suspense must stay or the test crashes. The rerun with the crash-test rule left this test as
  it was; a later rule for crashes in ordinary documented use now writes this assertion, and the
  rerun test fails on a fix that only renames the error.

It also noted three tests that read stricter than the issue but are right: luxon#724 accepts
any whole minute because the reporter shows 50 but asks for rounding, which could give 51;
luxon#848 checks for a day after the 29th because the real fix gives March 30, not the reporter's
guess of March 31; and valtio#349 limits calls so an infinite loop fails cleanly. Its one concern
was jotai#2168, [left out above](#left-out-jotai2168).

## Spot check

A separate agent judged a random 20 of the 29 confirmed tests as a maintainer would, with the
issue, the test, the maintainers' fix and their own test changes in front of it. **18 were correct
as written, 2 needed a minor edit, and 0 were wrong** (run 8: 16, 4 and 0).

- **Two crash tests check that the old error is gone instead of checking the right result
  (jotai#297, zod#1001).** Both reproduce the bug, but `not.toThrow(TypeError)` would also pass if
  the code wrongly succeeded or threw a different error. A maintainer would assert the outcome:
  the rendered value for jotai#297, a `ZodError` for zod#1001.

The verdicts are in [`spot-check/`](spot-check/). The spot check matched the AI-assisted review
on all 20: the same 18 correct and the same two needing an edit. It saw that jotai#2168 is
"essentially identical to the maintainers' own regression test" but took that as a sign of
quality, not of a test that may be recalled.

## Setup

All 50 issues installed with no config, including all 15 zod issues; zod's earlier pin of the
`nub` package manager does not affect these commits.
