# Measured cost and time on 10 unseen fixed issues

**The shipped team costs $0.37 and takes 2 minutes 5 seconds per issue at the median, under the
$0.50 and 5 minute bar. 9 of 10 issues ended with a test, and the maintainers' real fix confirms
all 9.** In all, the 10 issues cost $4.08. The most expensive took $0.86 and 4 minutes 41 seconds.

This is the first measurement of the shipped models (Sonnet 5.6 triager and reporter, Opus 5.6
reproducer and reviewer) on issues the team had never seen, with cost taken from the token counts
the API reported, cache reads and writes priced as billed. It replaces the estimate of $0.57 and
5.6 minutes, which assumed more thinking per call than the models used.

## The issues

Five from the jotai dataset that no earlier run used, picked to include old and hard ones, and the
newest fixed issues of two projects the tool had never run on, chosen by `trial plan`. Each ran at
the commit before the fix, and every claimed test was then run with the maintainers' fix applied.

| Issue | Verdict | Fix confirms | Cost | Time |
|---|---|---|---|---|
| TanStack/form#2317 | reproduced | yes | $0.23 | 2 min 00 s |
| TanStack/form#2254 | reproduced | yes | $0.86 | 4 min 41 s |
| TanStack/form#2238 | no test ran | | $0.62 | 2 min 48 s |
| pmndrs/jotai#65 | reproduced | yes | $0.38 | 1 min 53 s |
| pmndrs/jotai#490 | reproduced | yes | $0.37 | 2 min 36 s |
| pmndrs/jotai#1054 | reproduced | yes | $0.38 | 2 min 09 s |
| pmndrs/jotai#1177 | reproduced | yes | $0.27 | 4 min 32 s |
| pmndrs/jotai#2625 | reproduced | yes | $0.40 | 1 min 17 s |
| python-attrs/cattrs#230 | reproduced | yes | $0.29 | 1 min 05 s |
| python-attrs/cattrs#721 | reproduced | yes | $0.29 | 0 min 59 s |

Time runs from the start of the checkout to the report and includes installing the project and the
three runs with the real fix, which a live run does not do, so a live run is a little quicker.

**TanStack/form#2238 is the tool's miss, not the model's.** The test lives in
`packages/react-form` and imports `@tanstack/form-core`, whose built files did not exist yet, so
no test could run. The reporter said so and named the step that was missing.

## By agent

| Agent | Issues | Calls (median) | Output tokens (median) | Waiting on the API (median) | Cost (median) | Cost (all) |
|---|---|---|---|---|---|---|
| triager | 10 | 3 | 1,165 | 10 s | $0.041 | $0.38 |
| reproducer | 10 | 3 | 2,054 | 17 s | $0.147 | $2.37 |
| reviewer | 9 | 3 | 2,166 | 18 s | $0.131 | $1.20 |
| reporter | 10 | 1 | 392 | 3 s | $0.013 | $0.14 |

The reproducer is 58% of the spend and the reviewer 29%. At the median an issue spends 51 seconds
waiting on the API and the rest installing the project and running tests.

## Limits

Ten issues from three projects is a small sample: the median could move by several cents on another
ten. The two costliest issues were both TanStack Form, a monorepo where the reproducer needed more
attempts, so large monorepos may sit above the median. The test quality was checked only against
the real fix here, not by a person.

Rows, with every agent's calls, tokens, seconds and cost: [`rows.jsonl`](rows.jsonl). To run the
same measurement, start the `measure` workflow with `max_usd` set.
