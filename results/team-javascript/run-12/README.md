# Backtest: JavaScript and TypeScript, run 12 (50 new issues, 3 new projects)

Run 12 repeats run 11's measurement on 50 issues the team had not seen: 18 from React Hook Form, 12
from Redux Toolkit, 12 from TanStack Form and 8 from jotai (random seed 120). **Two things changed
since run 11: the projects and the tool.** Three of the four projects are new to the team, and only
jotai was in run 11. The tool has the fixes from run 11's review: each test also runs on the oldest
framework version the project's CI covers (#59), a monorepo package's tests run from that package
(#58), and a test that accepts two outcomes is flagged with the line to tighten (#60). Every agent
runs on Claude Opus 5.6, as in run 11. The code is at `f1a3999` and did not change during the run.

A test counts as **verified** only when it fails on the code before the fix and passes once the
maintainers' real fix is applied.

**34 of 39 claimed tests are confirmed by the real fix (87%, 95% CI 73% to 94%), and 34 of 39 bugs
end with a verified test (87%).** Run 11 had 33 of 37 (89%) and 33 of 38 (87%), so the two runs are
level within the margin of error. On jotai alone, 6 of 6 are confirmed, against 24 of 27 in run 11.
Two of the five misses come from the dataset, not from the test ([below](#the-five-misses)). Over
runs 7 to 12, 167 of 184 (91%, CI 86% to 94%); over runs 3 to 12, 263 of 294 (89%, CI 85% to 92%).
No confirmed test nearly copies the maintainers' own.

**Of 20 confirmed tests reviewed, 9 are correct as written (45%), 11 need a small edit and none is
wrong** ([review](#review)). Leaving out one style issue, components built without JSX, 16 of 20 are
correct (80%). Either way that is under the 95% bar.

| | Run 10 | Run 11 | Run 12 |
|---|---|---|---|
| Model, every agent | Opus 5.5 | Opus 5.6 | Opus 5.6 |
| Issues (new to the team each time) | 50 | 50 | 50 |
| Installed and ran a test with no config | 49 | 48 | 46 |
| Triaged as a bug | 37 | 38 | 39 |
| Tests claimed | 29 | 37 | 39 |
| Confirmed by the real fix | 23 of 29 (79%) | 33 of 37 (89%) | **34 of 39 (87%)** |
| Near-copies of the maintainers' test | 0 | 0 | 0 |
| Bugs ending with a verified test | 23 of 37 (62%) | 33 of 38 (87%) | **34 of 39 (87%)** |
| Correct as written, review of 20 | 16 | 16 | **9** |
| The same, leaving out the JSX style issue | 16 | 17 | 16 |
| Reports useful when no test was claimed (bar 4) | 20 of 20 | 10 of 11 | 7 of 7 |

| Project | Issues | Installed | Bugs | Claimed | Confirmed |
|---|---|---|---|---|---|
| react-hook-form/react-hook-form (new) | 18 | 18 | 18 | 18 | 15 (83%) |
| reduxjs/redux-toolkit (new) | 12 | 8 | 6 | 6 | 5 (83%) |
| TanStack/form (new) | 12 | 12 | 9 | 9 | 8 (89%) |
| pmndrs/jotai | 8 | 8 | 6 | 6 | 6 (100%) |
| **All** | **50** | **46** | **39** | **39** | **34 (87%)** |

The three new projects together stand at 28 of 33 (85%, CI 69% to 93%). The numbers per project are
too small to say that one is harder than another.

Rows for every case are in this folder, with `copied_share`, `near_copy` and the reviewer's
`tighten` note; checkout paths are replaced with `<checkout>`.

## The five misses

Each test fails on the code before the fix, as it should, and still fails with the fix the dataset
names.

**Two where the dataset names the wrong fix:**

- **react-hook-form#12665:** the dataset takes the first commit that names the issue, `ef80ff67`,
  which changes one line. The maintainers fixed the rest later, in #12675 (`845bb589`). **The test
  passes there, 3 of 3 runs.**
- **react-hook-form#12235:** the issue is labelled "work as designed". The commit in the dataset
  (#13777) is about form-level validation and does not touch the reported behaviour, which is still
  the same on the newest React Hook Form commit checked (`87636ffd`). There is no fix to check
  against.

They stay in the count as misses, as jotai#939 did in run 10. With #12665 checked against its full
fix and #12235 left out, the run would be 35 of 38 (92%, CI 79% to 97%).

**Two where the maintainers made the new behaviour opt-in:**

- **react-hook-form#12992:** the reporter expects `setValue` to respect the form's `delayError`.
  The fix adds a `delayError` option to `setValue`, off by default. The test does not set it.
- **TanStack/form#1109:** the reporter expects `onSubmitInvalid` to run on every invalid submit.
  The fix adds a form option, `canSubmitWhenInvalid`, off by default. **The reviewer saw this
  coming:** its `tighten` note covers the case where the maintainers choose an option.

**One where the test asserts more than the fix gives:**

- **redux-toolkit#4641:** the types refuse the reporter's matcher. With the fix they accept it, but
  when `isAnyOf(...)` is written inline, as in the issue, the effect's `action` still gets the wrong
  type, and the test checks that type. The maintainers' test puts the matcher in a `const` first.
  With that one change the team's test passes with the fix.

## The issues that did not install

**redux-toolkit#3778, #4942, #4957 and #5039.** Their lockfiles pull a package from `pkg.csb.dev`,
CodeSandbox's build host, which this run's machine is not allowed to reach. The install was rerun
by hand for #3778 to confirm that; the other three have the same entries in their lockfiles. All
four may install elsewhere. The case's own error only says that yarn exited with status 1.

The other 7 issues without a test were triaged as feature requests, and the maintainers' commits
for them are features or refactors.

## The older-version check

This is the first run with the check on from the start. It ran on the four jotai tests whose
commits install React 18 (#1086, #1416, #1815, #2098), on React 17, and on redux-toolkit#4749, on
React 18. **It caught nothing and turned down no right test:** all five fail before the fix and
pass with it on both versions. Five tests are too few to say how often it helps.

## Tests that accept two outcomes

The reviewers filled the `tighten` note on two of the 39 claimed tests: TanStack/form#1109, a miss,
and react-hook-form#10734, which is confirmed. The second compares the types of `useWatch()` and
`watch()`, so it would also pass if `watch()` were loosened instead. It is on the review sheet with
its note.

## Recheck and near-copies

All 39 claimed tests ran a second time, before and after the fix, with the same result: 34 hold and
the same five miss ([`recheck.jsonl`](recheck.jsonl)). No test reaches the near-copy limit (60% or
one run of 100 tokens); the highest is TanStack/form#1061 at 42%.

Two TanStack Form tests (#523 and #1055) sit in `react-form` and load the sibling package
`form-core`, which their fixes also change. Both were checked once more with `form-core` built
afresh from the fixed code, and both pass.

## Cost and time

Estimated from each case's recorded steps, with run 11's assumptions. No API key was used.

| Per issue | Run 11 | Run 12 | Bar |
|---|---|---|---|
| Cost, every agent on Opus 5.6, median | $0.68 | $0.72 (p90 $0.94) | $0.50 |
| Model time, every agent on Opus 5.6, median | 6.0 min | 6.1 min (p90 8.1) | 5 min |
| Cost, shipped mix, median | $0.57 | $0.60 (p90 $0.80) | $0.50 |
| Model time, shipped mix, median | 5.6 min | 5.7 min (p90 7.6) | 5 min |

**These estimates run high.** The [paid measurement](../../measured/README.md) of the shipped team
came to $0.37 and 2 minutes 5 seconds at the median, and it replaced an estimate of $0.57 and 5.6
minutes. So use this table to compare the two runs, not to judge the bar. Rows are in
[`cost-estimate.jsonl`](cost-estimate.jsonl) and
[`cost-estimate-shipped-mix.jsonl`](cost-estimate-shipped-mix.jsonl).

## Review

Reviewed by Sanket Jha, with Claude.

20 of the 34 confirmed tests (the spot check below says how they were drawn), each run on the code
before the fix and with the real fix. **9 are correct as written, 11 need a small edit and none is
wrong.** The review sheet's numbers are in brackets.

**Eight component tests without JSX:** react-hook-form#10021 (5), #10131 (6), #10804 (8), #12108
(9), #13129 (10) and #13505 (11), and TanStack/form#523 (16) and #1055 (18). They build components
with nested `React.createElement` calls in `.ts` files, while these projects write component tests
in JSX, in `.tsx` files. The edit is to rename the file and use JSX, and to keep the assertions,
except in #13129. These rewrites were not run. The cause is the file name the tool suggested, fixed
since ([below](#what-to-fix-in-the-tool)). **For seven of the eight this is the only problem, so
without it 16 of 20 are correct as written.**

**Four with another problem** (#13129 is in both groups):

- **react-hook-form#8749 (4) and #10734 (7): type tests in the wrong place.** Both pass on the buggy
  code under the project's Jest command, which does not check types; only the type check catches the
  bug. The edit moves them to `src/__typetest__` and uses `expectType`, as the project's other type
  tests do.
- **react-hook-form#13129 (10): a limit that is too loose.** The bug causes 201 validations and the
  real fix 1, but the test allows up to 99, so a partial fix with 51 still passes. The edit is
  `expect(resolver.mock.calls.length).toBeLessThanOrEqual(5)`.
- **TanStack/form#657 (17): a type error in the test file.** The test passes with the fix, but the
  project's type check fails on it. The edit is
  `form.setFieldValue('people[0].names[0]' as never, 'Leonardo5' as never)`.

These four edits were run again for this write-up, and all hold: each fails before the fix and
passes with it, the two type tests under the project's own `tsd` command. #657 has no type error
after its edit, and none of the other 19 files has a type error of its own under its project's
type check. Rows are in [`review-rerun.jsonl`](review-rerun.jsonl).

The other nine are correct as written: jotai#1086, #1416 and #1815 (1 to 3), react-hook-form#13592
(12), redux-toolkit#4267, #4749 and #5522 (13 to 15), and TanStack/form#2033 and #2054 (19, 20).
The review found no near-copy of a maintainers' test.

**What the review asks of the tool:**

1. Fail a test whose own file has type errors under the project's type check.
2. Put type-only tests where the project keeps its type tests.
3. When a test uses a numeric limit, set it close to the fixed value, not just below the buggy one.

## Spot check (model)

20 of the 34 confirmed tests, drawn at random in proportion to each project's count (9 React Hook
Form, 5 TanStack Form, 3 Redux Toolkit, 3 jotai; seed 12), were judged by separate agents as a
maintainer would: **18 correct as written, 2 with a small edit, none wrong.** Both edits
(react-hook-form#10804 and #13129) ask for JSX in place of nested `createElement` calls. Verdicts are in [`spot-check/`](spot-check/).

**It was far more lenient than the review of the same 20, so 18 is not the figure for bar 1.** They
agree on 11. It missed the type error in TanStack/form#657, passed react-hook-form#8749 and #10734
although Jest alone can't fail them, and praised the bound in react-hook-form#13129 instead of
asking for a tighter one. It also passed six of the eight component tests without JSX, calling it
only a style difference in #10021.

## What to fix in the tool

1. **Name component tests `.tsx`.** The setup note gives one file name for the whole project, by its
   most common test extension. In React Hook Form and TanStack Form that is `.ts`, though their
   component tests are `.tsx`, so 11 of the 39 tests build their page with nested `createElement`
   calls. Both spot-check edits come from this.
2. **Rebuild a sibling package after a change.** The local sandbox builds a missing sibling once and
   not again, so a trial fix, or the real one, in `form-core` can be tested against the old build.
   The reviewer of TanStack/form#523 saw a trial fix there have no effect.
3. **Refuse two `try_fix` calls at once.** One reviewer ran two side by side, and an edit was left in
   the checkout of redux-toolkit#4749. It was undone by hand before scoring.
4. **Pick the right fix when mining.** Leave out issues labelled "work as designed", and when several
   commits name an issue, check that the first one is the whole fix.
5. **Keep yarn's own output in a setup error,** which is where the reason is.

All five are fixed since this run. The figures above are as measured with the tool and dataset
the run used. The corrected dataset gives #12665 its full fix and leaves #12235 out
(`datasets/README.md`).

A few agents piped a tool's output through `python` or `grep` to read it, and one built a tool's
input with a short script, which their briefs do not allow. None reported reading the project's
history or the fix.
