# Recheck: confirmed tests run the way the project runs them

An AI-assisted review of run 10 found two confirmed tests that only passed because of how the sandbox ran
them. luxon#665 set `process.env.TZ` inside the test, which has no effect in Jest, so it passed
with the real fix only on a machine set to UTC; luxon's own test script runs in New York time.
zod#3246 imported from vitest, but zod's `npm test` at that commit runs ts-jest, where the file
does not load even with the fix.

The sandbox now runs every JavaScript test with the project's own runner, config file and time
zone, reruns any date or time test in a second zone, and flags tests that accept any error. This
folder rechecks every earlier confirmed test where that could matter: all luxon and dayjs tests
(date libraries) and every zod test from the years when zod had both runners installed, plus runs
9 and 10.

**91 of 95 still hold. Four no longer count:**

| Run | Case | Why |
|---|---|---|
| 10 | luxon#665 | With the real fix, fails in New York and passes only in UTC |
| 10 | zod#3246 | Imports vitest; zod's own command (ts-jest) cannot load it |
| 5 | zod#3512 | Imports vitest; zod's own command (ts-jest) cannot load it |
| 6 | dayjs#926 | On the code before the fix, passes in Pacific/Auckland (one of dayjs's own test zones), so it shows the bug only in some zones |

Their rows in the run folders now have `fail_to_pass: false` and a `recheck` note. The corrected
figures: run 5, 17 of 20; run 6, 21 of 27; run 10, 23 of 29; runs 7 to 10, 100 of 108 (93%, 95%
CI 86% to 96%); runs 3 to 10, 196 of 218 (90%, CI 85% to 93%).

Each row of [`recheck.jsonl`](recheck.jsonl) has the runs on the code before the fix (`base`) and
with the maintainers' fix (`fix`). A fourth run in either list is the second time zone, added only
when it gave a different result.
