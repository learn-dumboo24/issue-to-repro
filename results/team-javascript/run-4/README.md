# Backtest: JavaScript and TypeScript, run 4 (50 new issues)

Run 4 measures the rules added after run 3 on 50 issues the team had never seen (seed 37, drawn
from the 83 that runs 1 to 3 did not use). The team is the same: every agent on Claude Opus 5.5.
A test counts as **verified** only when it fails on the code before the fix and passes once the
maintainers' real fix is applied.

**27 of 31 claimed tests are confirmed by the real fix (87%, 95% CI 71% to 95%).** That is below
the 95% bar and below run 3's 31 of 32. Over runs 3 and 4 together, 58 of 63 (92%, CI 83% to
97%). All four misses came from the agents' judgment, not the runner; the rules that answer them
are below, and they have not yet been measured on new issues.

| | Run 3 | Run 4 |
|---|---|---|
| Issues (new to the team each time) | 50 | 50 |
| Installed and ran a test with no config | 48 | 45 |
| Triaged as a bug | 41 | 36 |
| Tests claimed | 32 | 31 |
| Confirmed by the real fix | 31 of 32 (97%) | 27 of 31 (87%) |
| Issues ending with a verified test | 31 | 27 |
| Bugs ending with a verified test | 31 of 41 (76%) | 27 of 36 (75%) |
| Reports useful when no test was claimed (bar 4) | 15 of 16 | 14 of 14 |
| API cost, median per issue | $0.32 | $0.32 (p90 $0.54) |
| Model time, median per issue | 4.4 min | 4.3 min (p90 7.0) |
| Reproducer calls, median per bug | 5 | 6 |

| Repository | Issues | Bugs | Claimed | Confirmed |
|---|---|---|---|---|
| colinhacks/zod | 28 | 19 | 16 | 13 |
| immerjs/immer | 7 | 7 | 6 | 6 |
| remeda/remeda | 7 | 3 | 3 | 2 |
| iamkun/dayjs | 6 | 6 | 5 | 5 |
| jquense/yup | 1 | 1 | 1 | 1 |
| unjs/ufo | 1 | 0 | 0 | 0 |

Rows for every case are in this folder, in the same format as earlier runs; checkout paths are
replaced with `<checkout>`.

## The four misses

- **remeda#822: a feature request triaged as a bug.** The reporter asked whether remeda could add
  an equivalent of lodash's `throttle` or change `debounce` to match lodash. The triager read the
  title as a debounce bug, and the test asserted lodash's timing. The maintainers added a new
  function (`funnel`) and left `debounce` as it was.
- **zod#4872: a test that contradicts the project's own test.** The issue asks for RFC 9562 UUIDs.
  The test asserted that `z.uuid()` accepts the Max UUID, which zod's existing "bad uuid" test
  lists as invalid on purpose. The maintainers' fix only updated comments to name RFC 9562.
- **zod#4856: the wrong entry point.** The reporter's code imports `zod`, and the text says "this
  is on V3". The test imported `zod/v3`; the maintainers fixed the crash in v4, which the
  reporter's import resolved to.
- **zod#6395: asserting a remedy the maintainers did not choose.** The issue shows that newline
  characters slip through `z.ipv6()`, `z.cidrv6()`, `z.url()` and `z.httpUrl()`. The test
  asserted that all four reject such input. The maintainers made the two IP checks reject it
  (those halves pass on the fix) but made the URL checks strip the characters from the returned
  value instead.

## What changed after run 4

- **Requests are not bugs.** The triager now labels as a feature request any ask to add an API,
  make a function behave like another library's, or change only documentation, when nothing the
  project documents is broken, even if the title reads like a bug.
- **An existing test that pins the behaviour means it is intended.** Before claiming, the
  reproducer looks at the project's tests for the call or input it uses; if one asserts the very
  behaviour the issue calls wrong, it gives up and names that test. The reviewer checks the same.
- **Test the reporter's import.** The reproducer imports the code the way the reporter's example
  does; a remark about versions does not change the entry point.
- **Assert the inconsistency, not the remedy.** When a fix could either reject an input or change
  what is returned, the test asserts only the inconsistency the reporter shows, so either fix
  passes. The reviewer rejects a test that only one remedy would pass.

The four cases were run again with these rules, as a check that the rules take effect rather than
as a measurement: remeda#822 is now triaged as a feature request; zod#4872 ends in a give-up that
names the "bad uuid" test; zod#4856 is now triaged as a feature request for v3 (no claim, so no
miss, though the maintainers treated it as a v4 bug); zod#6395 still claims rejection for all
four checks, and the reviewer accepted it, reading the issue's own comparison with the regex
pattern as a request to reject. That one is a genuine disagreement between the reporter's
expectation and the maintainers' choice; a test per check, as the rules already ask, would have
confirmed the two IP checks.

## Other results

- **Five zod checkouts did not install (zod#6561, #6643, #6657, #6659, #6712).** As in run 3, the
  newest zod pins a package manager called nub, which pnpm refuses. 45 of 50 installed (90%,
  exactly the bar); over runs 1 to 4, 193 of 200 JavaScript checkouts.
- **Five bugs ended without a claim.** The reproducer gave up on four: dayjs#1305 depends on the
  machine's time zone, which the sandbox fixes to UTC (a test it had verified was withdrawn);
  zod#1668 shows only in an engine without regex lookbehind (Safari), not in Node; zod#5560 is in
  the declaration files the package build emits, which a test of the sources never sees; zod#6050
  is about bundle size, and the built package the project's own tree-shaking test needs was not in
  the checkout. immer#720 never produced a test that failed for the right reason.
- **Reports are useful when there is no test (bar 4):** 14 of 14 name the code involved and what
  is missing, by the automatic check.
- **Cost and time (bar 5):** $0.32 median per issue (p90 $0.54, max $0.63) and 4.3 minutes of
  model time (p90 7.0); with the sandbox run times measured in run 3, about 4.8 minutes end to
  end. Both are under the $0.50 and 5 minute bar.
- **Run notes.** Three review briefs were first written to a wrong path because the driver was
  given a relative directory; the reviews were rerun from the right briefs and nothing else
  changed. The five zod setup errors are counted as issues but have no verdict.
