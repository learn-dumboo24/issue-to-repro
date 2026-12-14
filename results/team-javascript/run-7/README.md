# Backtest: JavaScript and TypeScript, run 7 (47 new issues, 7 repositories)

Run 7 measures the rules as they stand after run 6 on 47 issues the team had never seen (seed 47,
at most 15 per repository; immer, remeda, zustand, date-fns and commander.js had fewer unseen
issues left). The team is the same: every agent on Claude Opus 5.5. A test counts as
**verified** only when it fails on the code before the fix and passes once the maintainers' real
fix is applied.

**21 of 22 claimed tests are confirmed by the real fix (95%, 95% CI 78% to 99%).** Over runs 6
and 7, 43 of 49 (88%, CI 76% to 94%); over runs 3 to 7, 119 of 132 (90%, CI 84% to 94%). This
run meets the trust bar, but one run of 22 claims is not enough to say the bar holds: the
interval is wide and run 6 was at 81%.

| | Run 6 | Run 7 |
|---|---|---|
| Issues (new to the team each time) | 50 | 47 |
| Installed and ran a test with no config | 45 | 45 |
| Triaged as a bug | 32 | 33 |
| Tests claimed | 27 | 22 |
| Confirmed by the real fix | 22 of 27 (81%) | 21 of 22 (95%) |
| Bugs ending with a verified test | 22 of 32 (69%) | 21 of 33 (64%) |
| Reports useful when no test was claimed (bar 4) | 18 of 18 | 23 of 23 |
| API cost, median per issue | $0.38 | $0.46 (p90 $0.68) |
| Model time, median per issue | 5.0 min | 5.8 min (p90 8.6) |
| Model time, median per bug | 6.4 min | 6.4 min |
| Reproducer calls, median per bug | 8 | 8 |

| Repository | Issues | Installed | Bugs | Claimed | Confirmed |
|---|---|---|---|---|---|
| colinhacks/zod | 15 | 13 | 8 | 6 | 6 |
| iamkun/dayjs | 15 | 15 | 11 | 7 | 7 |
| immerjs/immer | 6 | 6 | 6 | 5 | 5 |
| remeda/remeda | 5 | 5 | 2 | 1 | 1 |
| pmndrs/zustand | 4 | 4 | 4 | 2 | 1 |
| tj/commander.js | 1 | 1 | 1 | 1 | 1 |
| date-fns/date-fns | 1 | 1 | 1 | 0 | |

Rows for every case are in this folder; checkout paths are replaced with `<checkout>`.

## The one miss

- **zustand#95: `create<Store>()` accepts properties that `Store` does not declare.** The test
  marks the extra properties with `// @ts-expect-error`. The commit linked to the issue ("Stricter
  types") tightened the state constraint instead: the reporter's `interface Store` no longer
  satisfies it, and the extra properties are still accepted. TypeScript does not check excess
  properties on an object returned from a callback, so the reporter's expectation may not be
  reachable; the test fails on the code before and after the fix alike.

## What else this run showed

- **Time per issue depends on the share of bugs.** A bug takes 6.4 minutes of model time at the
  median in both runs 6 and 7, and anything else under half a minute. With 33 of 45 installed
  issues triaged as bugs, the median issue is a bug, so the per-issue median moves from 5.0 to
  5.8 minutes with no change per bug. The reproducer takes 5.3 of those 6.4 minutes. Time per
  issue is over the 5 minute bar on this run.
- **Handing the reproducer what the triager read (after the run).** The reproducer used to start
  from the triage notes alone and read the same files again: 8 calls per bug at the median, 5.3
  of the 6.4 minutes. It now starts with the triager's search and read results. Estimated again
  from the same recorded steps, a bug takes 3.9 minutes (4 reproducer calls) and an issue 3.2
  minutes at the median, $0.26 per issue; run 6 comes to 3.0 minutes and $0.23
  (`cost-estimate-reads-handed-over.jsonl` here and in run 6). The agents in these runs already
  worked in one shared context, so the trust numbers carry over; the next run on new issues
  measures both together.
- **Reviewers disagreed on dayjs#881 and the case was withdrawn.** The issue asks whether
  `dayjs('1970-00-00', 'YYYY-MM-DD').isValid()` returning true is a bug. Two reviews asked for a
  strict-mode test, another pointed out that this dayjs version has no strict mode, and after
  three rounds the claim was dropped. One reviewer cited how dayjs later settled the question;
  that knowledge comes from the model, not from the checkout. Backtests on public projects
  cannot rule this out, which is why the shadow runs on open issues matter.
- **Setup (bar 3): 45 of 47 installed.** Two zod issues hit the lockfile and nub problems seen
  before.
- **The rule from run 6 (a type and its runtime value disagree) did not come up.**
