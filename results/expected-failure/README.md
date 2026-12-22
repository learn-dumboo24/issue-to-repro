# Tests a maintainer can commit before the fix

With a verified test, the report now also gives the same test marked as an expected failure, in a
folded section: a strict `xfail` in pytest, `test.failing` in Jest 28.1 and later, `test.fails` in
Vitest. Committed today, it passes in the project's CI while the bug is there, and fails once a fix
lands, which tells whoever fixed it to remove the marker. Before it is shown, the marked version is
run in the sandbox on the current code and must pass there.

This page checks the other half on fixed bugs: does the marked version fail once the real fix is
applied? It uses confirmed tests from the earlier backtests, all of them for Python and up to 8 per
JavaScript project (picked by a fixed hash of the issue), 172 in all, each run 3 times on the code
before the fix and 3 times with the maintainers' fix.

**Every marked test did both: 114 of 114 passed on the buggy code and failed with the real fix.**

| Runner | Confirmed tests | Marked | Passed before the fix and failed with it | Not marked |
|---|---|---|---|---|
| pytest | 70 | 69 | **69** | 1 already had a `skipif` marker |
| Vitest | 35 | 30 | **30** | 5 check types |
| Jest | 65 | 15 | **15** | 47 on Jest older than 28.1, 3 check types |
| Not set up | 2 | | | the source clone lacked the commits (commander) |
| **All** | **172** | **114** | **114** | |

**Why some tests get no marked version.** These get the plain test only, as before:

- **Older Jest.** `test.failing` arrived in Jest 28.1. Most of the 47 come from old commits (dayjs on
  Jest 22, valtio and yup on 25 to 27), so this is mostly an effect of backtesting: a project on a
  current Jest gets the marker.
- **Type checks.** A test that asserts a type (`expectTypeOf`, `@ts-expect-error`) is decided by the
  type checker, not the test runner, so a runner's marker cannot hold it back. A type-only test that
  is not recognised as one is still never offered: in the sandbox check, its marked version either
  passes at run time, so `.failing` fails, or fails the type check, and either way it does not pass.
- **Tests already marked**, skipped or written with `test.each`, where a second marker would change
  what runs.

**One problem found and fixed.** React Hook Form's Jest setup (jest-preview's `autoPreview`)
replaces the global `it` and `test` with wrappers that have no `.failing`, so the first three marked
React Hook Form tests could not load. The marked test now imports `it` and `test` from
`@jest/globals` when the project has it, and all 15 Jest tests above were run again with that
change.

Rows are in [`rows.jsonl`](rows.jsonl): for each test, the runner, whether it was marked and why
not, and the runs on the code before the fix (`base`) and with the fix (`fix`).
