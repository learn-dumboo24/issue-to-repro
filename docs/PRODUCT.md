# issue-to-repro: the product bar

The aim is a tool good enough that a team would pay for it. It is not for sale; "would pay for it"
is the quality bar. This page says who it is useful for, what would make it worth that, and the
roadmap to get there.

## Who it is useful for

**Maintainers of projects that get more bug reports than they can read**: open-source libraries,
frameworks and data tools with a public tracker. The costly step is the first one: reading a
report, setting up the right version, and finding out whether the bug is real. Metabase built an
internal agent for exactly this step ([Repro-Bot](https://www.metabase.com/blog/reprobot-github-issue-triage-agent),
April 2026); most teams will not build their own.

What they get: **a verified failing test for every reproducible bug report, or a clear reason why
it could not be reproduced.** A maintainer approves anything before it is posted. The tool stops at
the failing test and never writes fixes: a narrow job is what makes the output trustworthy.

## What would make it worth paying for

A maintainer would pay only if it saves more time than it costs to check. That needs five things,
each with a measurable bar:

| # | Quality | Bar | Today |
|---|---|---|---|
| 1 | **Trust:** a "reproduced" claim is right | 95% or more of claimed tests correct as written, on human review | Python: 70 of 72 (97%) confirmed by the maintainers' real fix, 9 repos; 16 of 20 sampled tests committable as written ([spot check](../results/team-opus/spot-check.md)). JavaScript: run 3, 31 of 32 (97%) confirmed, 18 of 20 committable as written, 0 wrong; run 4, 27 of 31 (87%); run 5, 17 of 20 (85%); run 6, 21 of 27 (78%), three of the five misses dayjs fixes that left the reporter's own example failing; run 7, 21 of 22 (95%); run 8, five new repositories, 28 of 28 (100%); run 9, 28 of 29 (97%), leaving out a test that nearly copies the maintainers' own; run 10, 23 of 29 (79%), four misses fixes that settled less or differently than the reporter asked and two tests that only passed outside the project's own test command; run 11, every agent on Opus 5.6 and the project's own test command from the start, 33 of 37 (89%), two misses fixes that settled less than the reporter asked, one right test a later reviewer dropped and one test that fails with the fix on React 17, which the project's CI also runs; run 12, three projects new to the team and jotai, 34 of 39 (87%), two misses where the dataset named the wrong fix (one only part of the fix, one an issue labelled "work as designed"), two where the maintainers made the new behaviour opt-in and one test that asserts more than the fix gives; 167 of 184 (91%) over runs 7 to 12 and 263 of 294 (89%) over runs 3 to 12, after rechecking 95 earlier tests the project's way ([recheck](../results/team-javascript/recheck-test-env/README.md)) ([run 3](../results/team-javascript/run-3/README.md), [run 4](../results/team-javascript/run-4/README.md), [run 5](../results/team-javascript/run-5/README.md), [run 6](../results/team-javascript/run-6/README.md), [run 7](../results/team-javascript/run-7/README.md), [run 8](../results/team-javascript/run-8/README.md), [run 9](../results/team-javascript/run-9/README.md), [run 10](../results/team-javascript/run-10/README.md), [run 11](../results/team-javascript/run-11/README.md), [run 12](../results/team-javascript/run-12/README.md)). **Not met:** under the bar on runs 7 to 12 on the fix check (91%). As written, on a model's review of 20: run 3, 19 correct; run 8, 16 correct and 4 needing a minor edit; run 9, 18 correct and 2 needing a minor edit; run 10, 17 correct and 3 needing a minor edit; 0 wrong. On a review of 20 per run (reviewed by Sanket Jha, with Claude): run 9, 18 correct as written (90%), 2 needing a stronger assertion, 0 wrong, the same verdicts as the model's; run 10, 16 correct (80%), 3 small edits, 1 wrong, all four missed by the model; run 11, 16 correct (80%), 4 small edits, 0 wrong, three of the edits missed by the model; run 12, 9 correct (45%), 11 small edits, 0 wrong, or 16 correct (80%) leaving out the seven tests whose only problem is components built without JSX; the model had found 18 correct. **Not met as written** (45% on the last review). No review by a person alone has been done yet, and the bar asks for one. The five tests confirmed in earlier jotai runs were rerun on React 17, which jotai's CI also tests, and none fails with the fix. Run 9's edits were crash tests that checked only that the old error was gone; run 10's were tests run outside the project's own command or time zone and tests that accepted any error, all now handled by the tool; run 11's were a test that held only on React 18, two that passed whichever of two fixes the maintainer chose and one component test without JSX; run 12's were eight component tests without JSX (the tool now asks for `.tsx` and JSX), two type tests that the project's Jest command can't fail, a call limit set far above the fixed value and a type error in a test file. The reviewer is told which older framework versions the project's CI tests and rejects assertions that hold only on the newest, and the report names the line to tighten once the maintainer picks a fix. Since then the test also runs on the oldest React the project's CI covers, which catches the React 18 case in the fix check, and tests that accept two outcomes are flagged for that line; a stricter rule was tried and made both run 11 cases worse ([reruns](../results/team-javascript/rerun-review-edits/README.md)). Whether as written reaches 95% needs a review by a person alone, which has not been done for any run yet |
| 2 | **Reach:** it reproduces most real bugs | 60% or more of reproducible bugs, across 8 or more repos | Python: 70 of 106 fixed issues (66%), 70 of 80 triaged as bugs (88%), 9 repos. JavaScript, run 8: 28 of 40 bugs (70%), 33 of 40 (82%) with the immutable-js rerun; run 9: 28 of 36 (78%); run 10: 25 of 37 (68%); run 11: 33 of 38 (87%); run 12: 34 of 39 (87%); 19 repos over eleven runs. Met on the fix check |
| 3 | **Zero setup:** works on a repo nobody configured | Sets up 90% of projects with no config file | 106 of 106 Python and 469 of 497 JavaScript checkouts built and ran a test with no config (the newest zod pins a package manager pnpm cannot follow); run 10, 49 of 50; run 11, 48 of 50 (two zod commits use nub, which the tool does not support); run 12, 46 of 50 (four Redux Toolkit commits pull a package from a host the run's machine could not reach). Met on backtests. On open bugs, today's zod and Preact Signals would not install and TanStack Form's linked packages would not build |
| 4 | **Useful when it fails:** a non-reproduction still helps | Every report names the code involved and what is missing (version, input, OS) | 34 of 34 Python and 60 of 61 JavaScript issues with no test claimed, by an automatic check (run 10, 20 of 20; run 11, 10 of 11, the miss a project the tool could not load, now fixed; run 12, 7 of 7); human review still to do |
| 5 | **Cheap and quick enough to run on every issue** | Under $0.50 and 5 minutes per issue, median | Python: estimated $0.27 and 3.8 minutes median for the default team; about $0.47 and 7 minutes if reasoning runs twice as long ([estimate](../results/team-opus/cost-and-time.md)). JavaScript: runs 3 and 4, $0.32 and 4.3 to 4.4 minutes of model time; run 5, $0.38 and 5.2 minutes; run 6, $0.38 and 5.0 minutes; run 7, $0.46 and 5.8 minutes; run 8, with the reproducer starting from what the triager read, $0.22 and 2.9 minutes (3.8 minutes per bug); run 9, $0.26 and 3.2 minutes (3.4 minutes per bug); run 10, $0.23 and 2.7 minutes (3.2 minutes per bug), all measured with every agent on Opus 5.5. Repriced for the shipped 5.6 mix (Sonnet 5.6 triager and reporter, Opus 5.6 reproducer and reviewer, about 30% more tokens for the same text), the same recorded steps of runs 9 and 10 come to $0.38 to $0.42 and 4.2 to 4.7 minutes per issue at the median, p90 $0.67 to $0.99. Run 11's recorded steps on Opus 5.6 come to $0.57 and 5.6 minutes for the shipped mix (p90 $0.95 and 9.1 minutes): the 5.6 models read more code than 5.5 did. Both rest on an assumed number of thinking tokens per call, more than the models used. **Measured** on 10 fixed issues the team had never seen (5 jotai, 3 TanStack Form, 2 cattrs), from the token counts the API reported: **$0.37 and 2 minutes 5 seconds per issue at the median**, at most $0.86 and 4 minutes 41 seconds, $4.08 in all; the reproducer is 58% of the spend and the reviewer 29%; 9 of 10 issues ended with a test and the real fix confirms all 9 ([measurement](../results/measured/README.md)). **Met on that sample**, which is small; the two costliest were TanStack Form monorepo issues |

Plus two that are not optional: issue text is treated as untrusted input, and the code under test
runs in a locked-down sandbox.

**On live issues the bars above are not enough.** On 25 open bugs with no fix yet, in 9 projects,
the team claimed 20 failing tests. Only 2 were worth offering to the maintainers: 10 issues already
had a fix, a test or a maintainer's plan in their comments, 4 needed the maintainers to choose the
behaviour first, 4 gained nothing over the reporter's own example, and 1 claim was wrong. The team
now reads an issue's comments and linked pull requests on live runs and says when an issue is
already covered. The live `/repro` workflow has run end to end on this repository's #41: a right,
verified test in 47 seconds.

## The agent team

A fixed pipeline of Claude agents on the Claude Messages API with tool use. Each agent has one job,
its own tools and its own model. The order stays fixed in code, because model-chosen hand-offs
failed in earlier live runs.

| Agent | Model (default) | Job | Tools |
|---|---|---|---|
| Triager | Claude Sonnet 5.6 | Reads the issue, finds the code, labels it bug / question / feature / duplicate / needs-info | search_code, read_file |
| Reproducer | Claude Opus 5.6 | Writes the smallest failing test and runs it | search_code, read_file, run_reproduction |
| Reviewer | Claude Opus 5.6, fresh context | Checks the test against the issue; rejects tests of invented behaviour; can try a small fix to see whether the test passes once the bug is gone | read_file, try_fix |
| Reporter | Claude Sonnet 5.6 | Writes the maintainer's comment | none |

The verdict never comes from a model. The sandbox runs the test several times in a locked-down
container; the reviewer can reject a test the sandbox verified, but can never accept one it did not.

The loop runs in our own code, not on a hosted agent platform, because the verdict has to come from
our own sandbox and the flow is controlled in code.

## Roadmap

| Step | What it delivers | Bar it moves |
|---|---|---|
| 1. Claude agent team (done) | Gemini and Google ADK removed; the four agents above; per-agent cost and token tracking | 1, 5 |
| 2. Wider backtest (done: 106 issues, 9 repos) | 100 or more fixed bugs from 8 or more Python repos, frozen and re-runnable; report per repo | 2 (and measures 1) |
| 3. Zero-setup environments (done) | Detects uv, pip, Poetry, Hatch, tox and nox setups; installs test extras; caches environments per commit | 3 |
| 4. Useful non-reproductions (done) | Structured reports: code located, what was tried, what is missing, a drafted question for the reporter | 4 |
| **5. One-step install (built, not yet run live)** | A GitHub Action any repo can add with its own Anthropic key: `/repro` comment trigger, maintainer approval, nothing posted without it | Makes 1 to 5 usable |
| 6. Beyond Python (done: 397 issues over eight runs, 15 repos) | JavaScript and TypeScript with vitest or jest, npm, pnpm and yarn lockfiles, monorepos, the Node release of the commit's era, type-level bugs checked with the project's `tsc` | 1, 2, 3, 5 |

Results per repository are in [results/team-opus](../results/team-opus/README.md) and
[results/team-javascript](../results/team-javascript/README.md) (runs 2 and 3:
[run-3](../results/team-javascript/run-3/README.md), run 4: [run-4](../results/team-javascript/run-4/README.md), run 5: [run-5](../results/team-javascript/run-5/README.md), run 6: [run-6](../results/team-javascript/run-6/README.md), run 7: [run-7](../results/team-javascript/run-7/README.md), run 8: [run-8](../results/team-javascript/run-8/README.md), run 9: [run-9](../results/team-javascript/run-9/README.md)).

What the JavaScript runs say to do next: the first run's misses were tests asserting more than the
reported symptom, so the reproducer now asserts only the symptom, and type-level bugs are checked
with `tsc`. The latest run's one miss asserted that nothing is thrown where the maintainers chose
a clear error, so a crash test now checks for that crash. Run 3 then met the trust bar (97%) and
run 4 did not (87%): a feature request triaged as a bug, a test contradicting the project's own
test, the wrong entry point, and a remedy the maintainers did not choose. The rules now cover all
four. Run 5, with three new repositories, reached 90% (18 of 20): one test compared two formatted
strings, and one issue was fixed by changing documentation only. It also showed that ts-jest's
type errors read as invalid (three correct immer tests lost; now fixed) and that the rule on
existing tests was too strong (now narrowed). Run 6 reached 81% (22 of 27): three dayjs fixes
did not change the reporter's own example, which still fails on dayjs today, and two zod tests
pinned one form of a fix where the maintainers chose another (the reproducer now gives up when a
type and its runtime value disagree and nothing says which is wrong). Run 7 reached 95% (21 of
22); its one miss expected a type error that TypeScript does not give for an object returned
from a callback. The reproducer took 5.3 of the 6.4 minutes a bug
needed, mostly reading again what the triager had read; it now starts with those results. Run 8,
on five repositories the team had never seen, confirmed 28 of 28 claims at 2.9 minutes and $0.22
per issue (3.8 minutes per bug). It also found two problems in the harness, now fixed: test runs
set `CI`, which made immutable-js load a build that does not exist, and the fix check left out
`.d.ts` files. Its two remaining kinds of lost bug are hangs and leaks, where a test written as
the reporter shows it never finishes, and issues with too little to go on. Run 9, after both fixes,
confirmed 28 of 29 claims at 3.2 minutes and $0.26 per issue; its one miss is a test the
maintainers' fix could not pass because the fix changed the API the reporter used. Two of its eight
lost bugs are type tests that ts-jest reports as a suite that failed to run rather than a failing
test (now counted as failing). A review of 20 of its tests found 18 correct as written, 2 that
check only that the old error is gone, and 0 wrong. The rule that crash tests also check the right
result (#32) fixes one of the two, and its extension to crashes in ordinary documented use, such
as a component that should render, fixes the other (jotai#297). The review also found that
jotai#2168's test nearly copies the maintainers' own, so it is left out of the counts and every
confirmed test is now checked for this.

Run 10, with both changes, first scored 25 of 29 claims at 2.7 minutes and $0.23 per issue, with
no near-copies. Four misses are fixes that settled less than, or differently from, what the
reporter asked: dayjs fixed only the `NaN` of four wrong outputs, luxon read a bare `15` as a day
where the reporter meant an hour, and two jotai commits closed issues without changing the
reported behaviour, or changed a narrower case.

A review of 20 of its confirmed tests then found 16 correct as written, 3 needing a small
edit and 1 wrong, where the model's own check had found none wrong. The weak spot was the test
environment. luxon#665 set `process.env.TZ` inside Jest, where it does nothing, so it passed only
on a UTC machine; zod#3246 imported vitest where zod's `npm test` runs ts-jest. Two others accepted
any error, so they passed when the fix was broken a different way. The sandbox now runs every test
with the project's own runner, config and time zone, reruns date and time tests in a second zone,
and the rules forbid catch-all errors (#36). Rerun, the four flagged cases came back as the
reviewer's edits, and six correct ones stayed confirmed, 10 of 10. A recheck of 95 earlier luxon,
dayjs and zod tests found two more that no longer hold. That makes run 10 23 of 29, runs 7 to 10
100 of 108 (93%) and runs 3 to 10 196 of 218 (90%), under the bar.

Shadow runs on open issues continue after every step, with a written review, so the trust number
is measured on issues no model has seen fixed.
