# Backtest: JavaScript and TypeScript, run 11 (50 new issues)

Run 11 repeats run 10's measurement on 50 issues the team had not seen: 33 from jotai, 16 from zod
and the last unseen one from dayjs. **Two things changed since run 10: the model and the test
runner.** Every agent runs on Claude Opus 5.6 (run 10: Opus 5.5), and every test runs with the
project's own test command, config and time zone (#36), which run 10 only got afterwards. The
difference between the two runs can't be put down to either one alone. The agents' rules are the
same as after run 10 and did not change during the run (code at `2ae52b7`).

The shipped team is a different mix: the project's owner chose Claude Sonnet 5.6 for the triager
and the reporter, with Opus 5.6 for the reproducer and the reviewer. This run does not measure how
well Sonnet 5.6 triages.

A test counts as **verified** only when it fails on the code before the fix and passes once the
maintainers' real fix is applied.

**33 of 37 claimed tests are confirmed by the real fix (89%, 95% CI 75% to 96%), and 33 of 38 bugs
end with a verified test (87%). Cost and time are over the bar: $0.68 and 6.0 minutes per issue at
the median, or $0.57 and 5.6 minutes for the shipped mix.** The run first scored 34; a
review then found one test that fails with the real fix on React 17, which jotai's CI also lists
([below](#review)). Of 20 tests reviewed, 16 are correct as written, 4 need a small edit and
none is wrong. Over runs 7 to 11, 133 of 145 (92%, CI 86% to 95%); over runs 3 to 11, 229 of 255
(90%, CI 85% to 93%). No confirmed test nearly copies the maintainers' own.

| | Run 9 | Run 10 | Run 11 |
|---|---|---|---|
| Model, every agent | Opus 5.5 | Opus 5.5 | **Opus 5.6** |
| Test runner | Sandbox defaults, then rechecked the project's way | Sandbox defaults, then rechecked the project's way | **The project's own command, config and time zone** |
| Issues (new to the team each time) | 50 | 50 | 50 |
| Installed and ran a test with no config | 50 | 49 | 48 |
| Triaged as a bug | 36 | 37 | 38 |
| Tests claimed | 29 | 29 | 37 |
| Confirmed by the real fix | 28 of 29 (97%) | 23 of 29 (79%) | 33 of 37 (89%) |
| Near-copies of the maintainers' test | 1 (left out) | 0 | 0 |
| Bugs ending with a verified test | 28 of 36 (78%) | 23 of 37 (62%) | 33 of 38 (87%) |
| Correct as written, review of 20 | 18 | 16 | 16 |
| Reports useful when no test was claimed (bar 4) | 20 of 20 | 20 of 20 | 10 of 11 |

| Repository | Issues | Installed | Bugs | Claimed | Confirmed |
|---|---|---|---|---|---|
| pmndrs/jotai | 33 | 33 | 28 | 27 | 24 |
| colinhacks/zod | 16 | 14 | 9 | 9 | 9 |
| iamkun/dayjs | 1 | 1 | 1 | 1 | 0 |

The mix of repositories also differs: two thirds of this run is jotai, and none of it is luxon,
which gave two of run 10's six misses. zod#6557 and zod#6684 could not be installed: those commits
use nub, a package manager the tool does not support.

Rows for every case are in this folder, with `copied_share` and `near_copy` on each confirmed test;
checkout paths are replaced with `<checkout>`.

## The four misses

The first three fail on the code before the fix, as they should, and still fail with the real fix.
The fourth is jotai#1668, found by the [review](#review).

- **dayjs#831:** the reporter proposes a corrected Czech locale file, with `o %s` for the future.
  The maintainers wrote `za %s`. Four of the file's five tests pass with the fix; the one for the
  future prefix does not.
- **jotai#510:** the todos example crashes with `index not found` when a filtered-out item is still
  on screen. The fix (#541) returns `undefined` for such an item and logs a warning. The test's
  item reads `item.title`, as the example does, so it still crashes, now on `undefined`.
- **jotai#568:** the reporter's async storage returns `null` for a missing key, and they expect the
  default value. With the fix (#569) `null` is still taken as a stored value; a storage has to
  throw for a missing key. **The team had the right test and dropped it:** the first reviewer asked
  for a storage that throws, the second asked for the reporter's `null` again. The dropped
  second-round test passes with the real fix. Reviewers start fresh each round and do not see
  what the last one asked for.

## The bug with no test

**jotai#1812** was given up because the tool could not load the project: its `test` script starts
jest with `--experimental-vm-modules`, and the runner starts jest without that flag. This is a gap
in the tool, not in the issue. Its report names the code and says nothing is missing from the
reporter, which is why it fails the automatic usefulness check; the other 10 reports pass.

The 10 issues triaged as not a bug are nine feature requests and one question.

## Recheck and near-copies

All 37 claimed tests ran a second time after scoring, before and after the real fix, with the
project's own command, config and time zone. **The 34 tests confirmed at that point held
and the three misses still missed** ([`recheck.jsonl`](recheck.jsonl)). This ran on the React
version each commit installs, so it could not catch jotai#1668.

One test needed care. zod#1246 is a type error that ts-jest reports. Rerun after the fix check, it
passed on the code before the fix, because the runner keeps one jest cache and ts-jest does not
check a cached file again. With the cache emptied it fails before the fix and passes after it. The
scores are not affected, since scoring runs the unfixed code first, but the runner should not share
that cache between the two.

No confirmed test reaches the near-copy limit (60% or one run of 100 tokens). The highest are
jotai#1213 (56%, longest run 57) and zod#4089 (42%). The agents on three jotai issues (#351, #373
and #510) said they recalled something of the upstream fix or test; the first two
tests share 8% and 20% with the maintainers' own, and the third is a miss.

## Cost and time

Estimated from each case's recorded steps, as in earlier runs, at $4 and $20 per million tokens in
and out, with the 5.6 models' 30% larger token counts:

| Per issue | Every agent on Opus 5.6 (this run) | Shipped mix, same steps | Bar |
|---|---|---|---|
| Cost, median | $0.68 (p90 $1.07) | $0.57 (p90 $0.95) | $0.50 |
| Model time, median | 6.0 min (p90 9.5) | 5.6 min (p90 9.1) | 5 min |
| Model time, median per bug | 6.2 min | 5.8 min | |

The same estimate puts the steps of runs 9 and 10 at $0.38 to $0.42 and 4.2 to 4.7 minutes for the
shipped mix. Most of the rise is extra work, not longer tokens: without the larger token counts
this run would still come to $0.61 and 5.9 minutes. The median triager makes 8 calls, its limit, up
from 5, and the reproducer 5 per bug, up from 3. The shipped-mix column assumes that Sonnet 5.6
would take the same steps, which this run did not test. Rows are in
[`cost-estimate.jsonl`](cost-estimate.jsonl) and
[`cost-estimate-shipped-mix.jsonl`](cost-estimate-shipped-mix.jsonl).

## Review

Reviewed by Sanket Jha, with Claude.

The same 20 confirmed tests that the model's spot check judged were reviewed, each run on
the code before the fix and with the real fix. **16 are correct as written (80%), 4 need a small
edit and none is wrong.** That is still under the 95% bar. The four findings and their edits were
run again for this write-up, and all hold: each edited test fails before the fix and passes with it.
The review first counted 17 and 3; jotai#30 was added after run 12's review asked for the same edit.

- **Small edit, and no longer counted: jotai#1668.** The test waits for `value: 2`, which needs the
  mount effect to run twice. Strict mode does that only from React 18; on React 17 the page shows
  `value: 1`, and the test fails even with the real fix. The edit is
  `await findByText(/value: [12]/)`, since the bug is that no value ever appears. It passes with
  the fix on React 17 and 18.
- **Small edit: zod#2734.** The test passes if symbol keys work or if they are refused with an
  error, which are opposite behaviours. The edit parses `{ foo: "foo", [bar]: "bar" }` and expects
  the same object back with `toEqual`.
- **Small edit: jotai#1347.** The test accepts an error that is thrown or only logged. The issue
  allows both, but the maintainers chose to throw. The edit is
  `expect(() => atomWithStorage('prefs', { x: 1 }, throwingStorage)).toThrow('Cannot load prefs')`,
  with no component.
- **Small edit, found later: jotai#30.** The component and the render call are nested
  `React.createElement` calls in a `.ts` file. jotai's only test file at that commit is `.tsx` and
  uses JSX, and so does the maintainers' test for this fix. The edit renames the file to `.tsx` and
  writes both in JSX; the assertions stay. No other test reviewed in runs 9 to 11 has this problem.

jotai#74 is correct with one remark: its issue only links to a sandbox, so the scenario is
inferred, but the failure is an atom initialization error like the one in the title.

**Why jotai#1668 does not count.** It passes under jotai's own test command, which uses React 18,
and the issue is about React 18. But jotai supports React 16.8 and up and lists 17.0.0 in its CI
matrix, and a regression test that fails there with the bug fixed can't be committed. The
[earlier recheck](../recheck-test-env/README.md) dropped dayjs#926 for the same reason: it held in
only some of the time zones the project tests. One caution: at this commit the CI job has a step
that removes `tests/react`, where this test sits, and its condition is written so that it looks
always true. The step was removed later that month, in jotai's #1671.

**No other confirmed test here depends on React 18 this way.** All ten confirmed on a React 18
checkout were run on React 17.0.0 with Testing Library 12.1.4, as jotai's CI does, and the other
nine pass with the real fix: #911, #1180, #1213, #1330, #1347, #1445, #1658, #2084 and #2314. For
#1213 and #1445 the bug itself shows only on React 18, so on React 17 those two pass before the fix
as well. React 16 was not tried. Neither were the five React 18 jotai tests confirmed in earlier
runs (#1235, #1359, #1956, #2014 and #2168). Rows are in
[`review-rerun.jsonl`](review-rerun.jsonl).

## Spot check (model)

A separate agent judged the same 20 as a maintainer would:

| Verdict | Review | Model |
|---|---|---|
| Correct as written | 16 | 19 |
| Small edit | 4 (jotai#1668, zod#2734, jotai#1347, jotai#30) | 1 (zod#2734) |
| Wrong | 0 | 0 |

They agree on 17 of 20. The model found the zod#2734 edit and missed all three jotai ones, so, as in
run 10, it is more lenient than the review. The verdicts are in [`spot-check/`](spot-check/).

## What to do next

1. Start jest with the Node flags the project's `test` script uses (jotai#1812; done, #51).
2. Give the check with the fix its own jest cache (zod#1246; done, #51).
3. Show each reviewer what earlier reviewers asked for (jotai#568; done, #51).
4. When a project's CI tests several framework versions, also run the test on the oldest one that
   can run it (jotai#1668).
5. When an issue allows two fixes, tell the maintainer which line to tighten once they choose
   (zod#2734, jotai#1347).
6. Cut the triager's and reproducer's reading, which is what puts cost and time over the bar.

26 unseen JavaScript issues are left, all from jotai, so a run 12 needs new repositories.
