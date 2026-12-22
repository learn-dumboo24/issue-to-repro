# Rerunning the cases the reviews edited

**Of the reviews' edits in runs 9 to 11, one kind is still open: a test that passes on two
outcomes when the issue allows two fixes. A stricter rule did not fix it, so the tool flags such
tests and names the line to tighten instead. The React 17 run now stops the other kind from
coming back: on a fresh run, jotai#1668 gave up instead of claiming a test that only React 18
passes.**

## The edits, and what handles them now

| Run | Issue | Edit | Handled by |
|---|---|---|---|
| 9 | zod#1001 | asserted only that the old error was gone | crash-test rule (#32); rerun confirmed |
| 9 | jotai#297 | same, in ordinary documented use | rule for crashes in documented use; rerun confirmed |
| 10 | luxon#665 (wrong) | set `process.env.TZ` inside Jest | runs in the project's own time zone, and a second one; rerun confirmed |
| 10 | zod#3246 | imported vitest where the project runs jest | runs the project's own command, notes the wrong runner; rerun confirmed |
| 10 | zod#5842 | try/catch that passed on any error | catch-all rule and sandbox note; rerun confirmed |
| 10 | dayjs#1061 | accepted an error, a falsy value or a Dayjs object | catch-all rule; rerun asserts a falsy result |
| 11 | jotai#1668 | count only React 18 reaches | test now also runs on React 17 (#59); fix check and `try_fix` catch it |
| 11 | zod#2734 | symbol keys kept or refused | flagged for `tighten` (below) |
| 11 | jotai#1347 | error thrown or only logged | flagged for `tighten` (below) |
| 11 | jotai#30 (found later) | nested `createElement` calls in a `.ts` file | component tests are now asked for in `.tsx` and JSX (#64); not rerun |

## Fresh runs of the three run 11 cases

Each ran with the current tool on the local sandbox, with this session's own agents (no API key):
the reproducer and reviewer prompts, tools and limits of the shipped team, at most 3 rounds. A first
pass used prompts that named these issues as examples; those hints gave the answer away, so they
were removed from the prompts and every case was run again from scratch. Only the clean runs count.

- **jotai#1668:** the reproducer saw the React 17 result, avoided asserting the React 18 count, and
  could not build a test that shows the stuck fallback the reporter describes, so it gave up. No
  wrong claim: a miss for reach, not for trust.
- **zod#2734**, with a rule asking for one outcome: the reproducer avoided the open question
  (declared symbol keys: kept, or refused with an error) and tested `.passthrough()` instead. The
  reviewer accepted it, but the maintainers' fix (#6448) supports declared symbol keys only, so the
  test fails with the real fix. Worse than run 11, whose either-or test the fix confirmed.
- **jotai#1347**, same rule: the reviewer read the reporter's "at the very least logged" as
  allowing a log, and over three rounds the test became "the error is logged with console.error".
  jotai's fix throws instead, so the test cannot even load with the fix. Worse than run 11.

In both cases the issue does leave the choice open, so no rule can pick the maintainers' fix ahead
of time. The stricter rule was dropped. What stays: the sandbox notes a test that accepts more than
one outcome, so the reviewer fills `tighten` and the report shows **Once you choose a fix** with
the line to change. Among every saved JavaScript test from runs 1 to 11, that note marks exactly
these two.

## What would need a review by a person alone

None has been done yet; the reviews of runs 9 to 11 were by Sanket Jha, with Claude.

- Whether a test flagged for `tighten`, shown with the line to change, counts as correct as
  written. Under the current bar it does not, which caps "correct as written" below 100% on issues
  that leave the fix open.
- Tests from a run with the React 17 check in place: the next JavaScript run on jotai is the first
  where it can change a claim before a person sees it.

Rows: [`rows.jsonl`](rows.jsonl), one per case and pass, with the last test, the React 17 runs and
every review.
