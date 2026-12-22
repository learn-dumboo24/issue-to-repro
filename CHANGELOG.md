# Changelog

All notable changes are listed here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow
[Semantic Versioning](https://semver.org/).

## [Unreleased]

### Fixed
- **The five tool faults found in run 12.**
  - A project whose tests are mostly `.ts` but whose component tests are `.tsx` (React Hook Form,
    TanStack Form) is told to name a component test `.tsx` and write it in JSX.
  - In the local sandbox, a workspace package the test depends on is built again when its files
    changed after the sandbox built it, so a trial fix or the real fix there takes effect.
  - A second `try_fix` on the same checkout is refused while one is running, and so is a
    reproduction run while a trial fix is applied.
  - Mining takes a fix's follow-up commits within 30 days (not backports or reverts) and leaves
    out issues labelled as not a bug. `datasets/react-hook-form.jsonl` is corrected to match.
  - A failed setup command's error keeps what it printed on stdout, where yarn gives the reason.
- **The reviews of runs 9 to 12 are credited as "Reviewed by Sanket Jha, with Claude".** The
  README, product page, run write-ups and this changelog had called the first three human reviews,
  then AI-assisted. No review by a person alone has been done yet, which the 95% bar asks for.
- **Run 11's review is 16 of 20 correct as written, not 17.** jotai#30 builds its component with
  nested `createElement` calls in a `.ts` file, where jotai's own test uses JSX in `.tsx`, the same
  small edit that run 12's review asks for. The confirmed count, 33 of 37, does not change.

### Added
- **A verified test also comes marked as an expected failure,** ready to commit before the bug is
  fixed: a strict `xfail` in pytest, `test.failing` in Jest 28.1 and later, `test.fails` in Vitest.
  It is shown in a folded section of the report only after it passed in the sandbox on the current
  code. On 172 confirmed backtest tests, all 114 that could be marked passed before the fix and
  failed with the real fix ([results](results/expected-failure/README.md)). Type-level tests,
  tests on older Jest and tests already marked get the plain test only.
- **Tests also run on the oldest framework version the project's CI covers.** When CI tests an
  older React than the checkout has (jotai: 17 beside 18), setup installs it beside the checkout,
  and a reproduced test runs there too, in a copy. A test that passes with the fix only on the
  newer version is not confirmed by the fix check, and `try_fix` reports it to the reviewer;
  a bug that shows only on the newer version (jotai#1235) is fine. On jotai#1668, #1235 and
  #1330 this gives the review's verdicts.
- **From the review of run 11** (16 correct as written, 4 small edits, 0 wrong):
  - when the project's CI also tests an older React, Vue, Svelte or Preact than the checkout has,
    the run says so and the reviewer rejects assertions that hold only on the newer one
    (jotai#1668 expected a count only React 18 reaches);
  - when an issue allows two fixes and the test rightly accepts either, the reviewer names the
    assertion to tighten, and the report shows it under **Once you choose a fix** (zod#2734,
    jotai#1347).
- `backtest usage` and a **Measure cost and time** workflow: the shipped team on unseen fixed
  issues, with the cost and time the API reported per issue and per agent, under a spending limit.
  Backtest rows now keep each agent's usage.
- **Measured cost and time** on 10 unseen fixed issues (jotai, TanStack Form, cattrs): $0.37 and
  2 minutes per issue at the median, 9 of 9 claimed tests confirmed by the real fix
  ([results](results/measured/README.md)). `trial plan` now quotes the measured median.
- **The reviewer can try a fix.** `try_fix` applies a small change to the code, runs the candidate
  test with it in the sandbox and undoes the change. A test that still fails with a right fix, or
  passes with one that leaves the bug in place, is rejected. In the open bugs run, trying a small
  fix is what proved both tests worth offering.
- **Exact cost and usage per agent.** Each call's cost now comes from the token counts the API
  reports, with cache writes at 1.25x and cache reads at 0.1x the input price, and a fallback
  priced as the model that answered. Runs record calls, tokens, time waiting on the API and cost
  per agent; the `/repro` run page shows them. Earlier figures priced every prompt token as
  uncached input, so they were upper bounds.
- **Live runs read the issue's discussion.** `/repro` and shadow runs show the agents the issue's
  comments (the newest 30) and the pull requests that link to it, with their state and changed
  files, quoted as untrusted text. When a fix, a test or a maintainer's plan is already there, the
  triager labels the issue `already_covered` and the report says **ALREADY COVERED** instead of
  writing a test nobody needs. Backtests still hide the discussion, which would give the fix away.
- **A rehearsal of `/repro` in CI** (`.github/workflows/rehearse.yml`). It runs /repro's own steps
  (now shared in `.github/actions/reproduce`) on #41 of this repository, luxon#728 and zod#6200
  with canned model replies sent through the real SDK code: the install, the Docker sandbox and
  the run page are real, and a hand-written failing test must come out verified. No key, no cost.
- **The run page shows what a run cost.** The `/repro` summary gives the model cost (at most)
  and the team's time; the comment posted on the issue does not.
- **A trial on your own fixed issues** (`examples/issue-to-repro-trial.yml`,
  `.github/workflows/trial.yml`, `issue-to-repro trial plan|run`). The plan picks the repository's
  newest fixed issues and states the cost without any model call; the run needs a spending limit,
  stops before any issue that could pass it, runs only in the Docker sandbox, checks each test
  against the maintainers' real fix and posts nothing. `dataset build` can look up only the newest
  fixes, so a large history costs few API calls.
- **JavaScript and TypeScript projects tested with vitest or jest.** A Node checkout gets its
  pinned Node or the LTS of the commit's era, an install from its own npm, pnpm or yarn lockfile
  with scripts off, and its own test runner with a JSON reporter. Monorepos run a test from the
  nearest workspace package that names a runner. Vitest's typecheck mode is handled. The Docker
  sandbox runs Node tests from a writable copy in `/tmp`. Seven JavaScript datasets (233 issues)
  are built by CI from `datasets/sources-js.json`.
- A JavaScript backtest of 50 issues from 7 repositories: 33 of 37 claimed tests confirmed by the
  real fix, 33 of 50 issues verified, 19 of 20 sampled tests committable as written
  ([`results/team-javascript/`](results/team-javascript/README.md)).

- **Type-level tests are checked with the project's `tsc`.** A test file with `expectTypeOf`,
  `assertType` or `// @ts-expect-error` is also type-checked (the nearest tsconfig, only that file),
  and a type error inside it fails the test. Vitest's typecheck mode had reported such a file as
  passing (zod#4840).
- JavaScript backtests 2 and 3 on 100 issues the team had not seen: 35 of 39 and then 31 of 32
  claimed tests confirmed by the real fix, $0.32 and about 4.9 minutes per issue at the median,
  18 of 20 sampled tests committable as written
  ([`results/team-javascript/run-3/`](results/team-javascript/run-3/README.md)).
- JavaScript backtest 4 on 50 more new issues: 27 of 31 claimed tests confirmed by the real fix
  (87%, below the 95% bar), $0.32 and 4.3 minutes of model time per issue at the median
  ([`results/team-javascript/run-4/`](results/team-javascript/run-4/README.md)).
- JavaScript backtest 5 on 50 new issues from 7 repositories: 18 of 20 claimed tests confirmed
  ([`results/team-javascript/run-5/`](results/team-javascript/run-5/README.md)).
- **A type error that ts-jest reports in the test file is a failure**, not a load error, so a
  type-level test in a ts-jest project counts (immer#512, #785, #839).
- A checkout whose tests use a runner other than vitest or jest is recorded as a setup error.
- An install that times out is recorded as a setup error for that case; preparing the cases after
  it goes on.
- When a declared type and its runtime value disagree and nothing in the issue, the docs or the
  existing tests says which side is wrong, the reproducer gives up and the reviewer rejects.
- JavaScript backtest 6 on 50 new issues: 22 of 27 claimed tests confirmed (81%); three misses
  are dayjs fixes that left the reporter's own example failing
  ([`results/team-javascript/run-6/`](results/team-javascript/run-6/README.md)).
- **The reproducer starts with what the triager searched and read**, so it does not read the same
  code again. On the steps recorded in runs 6 and 7, this cuts reproducer calls per bug from 8 to
  3 or 4, and the median issue from 5.0 and 5.8 minutes to 3.0 and 3.2 minutes and from $0.38 and
  $0.46 to $0.23 and $0.26.
- Five more JavaScript datasets, 176 issues the team has not seen: moment/luxon (42),
  immutable-js/immutable-js (7), pmndrs/jotai (107), pmndrs/valtio (17) and reduxjs/redux (3),
  listed in `datasets/sources-js.json`. A test checkout of each installed with no setup, except
  the oldest luxon commits, whose dependencies include a GitHub tarball the install cannot fetch.
- **Near-copies of the maintainers' own test are flagged.** `backtest overlap`, and every new
  backtest, measures how much of a confirmed test repeats, in runs of 12 tokens or more, test code
  the fix commit added and the issue does not show. A test at 60% or more, or with one run of 100
  tokens, may be recalled rather than worked out from the issue; reports count these apart. Of
  281 confirmed tests so far, only jotai#2168 is flagged (86%, a run of 131).
- JavaScript backtest 11 on 50 new issues (jotai, zod, dayjs), with every agent on Opus 5.6 and
  the project's own test command from the start: 33 of 37 claimed tests confirmed by the real fix
  (89%), 33 of 38 bugs with a verified test, no near-copies. A review of 20 of the tests found 16
  correct as written, 4 needing a small edit, 0 wrong; one of the four, jotai#1668, fails on
  React 17 with the real fix and no longer counts. Cost and time are over the bar: $0.68
  and 6.0 minutes of model time per issue at the median, or $0.57 and 5.6 minutes for the shipped
  mix ([`results/team-javascript/run-11/`](results/team-javascript/run-11/README.md)).
- JavaScript backtest 10 on 50 new issues (jotai, zod, luxon, dayjs, valtio): 23 of 29 claimed
  tests confirmed by the real fix, no near-copies; $0.23 and 2.7 minutes of model time per issue
  at the median. A review of 20 of the tests found 16 correct as written, 3 needing a small edit,
  1 wrong. Four misses are fixes that settled less than, or differently from, what the reporter
  asked; two are tests that only passed outside the project's own test command
  ([`results/team-javascript/run-10/`](results/team-javascript/run-10/README.md)).
- A recheck of 95 earlier confirmed luxon, dayjs and zod tests with the project's own test command
  and time zones: 91 still hold; zod#3512 (run 5) and dayjs#926 (run 6) no longer count
  ([`results/team-javascript/recheck-test-env/`](results/team-javascript/recheck-test-env/README.md)).
- JavaScript backtest 9 on 50 new issues (zod, jotai, luxon, valtio): 28 of 29 claimed tests
  confirmed by the real fix, leaving out jotai#2168, whose test nearly copies the maintainers'
  own; $0.26 and 3.2 minutes of model time per issue at the median. A review of 20
  of the tests found 18 correct as written, 2 needing a stronger assertion, 0 wrong
  ([`results/team-javascript/run-9/`](results/team-javascript/run-9/README.md)).
- JavaScript backtest 8 on 50 issues from five repositories the team had never seen (luxon,
  jotai, valtio, immutable-js, redux): 28 of 28 claimed tests confirmed by the real fix; $0.22 and
  2.9 minutes of model time per issue at the median, 3.8 minutes per bug. Run again after the `CI`
  fix, all five immutable-js bugs end with a confirmed test
  ([`results/team-javascript/run-8/`](results/team-javascript/run-8/README.md)).
- JavaScript backtest 7 on 47 new issues: 21 of 22 claimed tests confirmed (95%); $0.46 and 5.8
  minutes of model time per issue at the median
  ([`results/team-javascript/run-7/`](results/team-javascript/run-7/README.md)).
- **Dataset mining follows squash merges.** A commit that names only its pull request
  ("Fix x (#456)") is linked to the one issue that pull request's description closes, so
  projects that squash-merge yield cases too. The JavaScript datasets grow from 233 to 397
  issues: 135 more from zod, dayjs, remeda and immer (existing cases unchanged), and three new
  repositories, commander.js, date-fns and zustand.

### Changed
- **Tests that accept two outcomes are flagged for `tighten`.** The sandbox notes a test that passes
  on more than one outcome (a list of accepted results, an error thrown or only logged), so the
  reviewer names the assertion the maintainer tightens. Among all saved JavaScript tests the note
  marks exactly the two run 11 tests the review edited for this (zod#2734, jotai#1347).
  A stricter rule, asking for one outcome, was tried on fresh runs of both and made each worse,
  so it is not used. Prompts no longer name the issues they were learned from.
- README and the product bars bring in JavaScript run 11 and the open bugs run, and say plainly
  which bars are not met: trust as written (95%) and cost and time for the shipped models. The
  trial's cost per issue is now $0.57, run 11's estimate.
- **Model calls stream.** With thinking and `max_tokens` at 32,000, the Anthropic SDK refuses a
  non-streaming call that could run past ten minutes; the first live `/repro` run stopped there
  before sending anything. Each call now streams and returns the final message.
- **The shipped team moves to the 5.6 models:** the reproducer and reviewer on Claude Opus 5.6,
  the triager and reporter on Claude Sonnet 5.6 (was Haiku 5.5), in `config.py`, `repro.yml` and
  `shadow.yml`. Both get the server-side refusal fallback; `anthropic_max_tokens` rises to 32,000
  because thinking counts toward it and the 5.6 tokenizer uses about 30% more tokens. Prices are
  added, and the cost estimate counts the larger token counts. Repriced, runs 9 and 10 come to
  $0.38 to $0.42 per issue at the median instead of $0.23 to $0.26.
- **Shadow mode covers JavaScript and runs with agents outside the process.** The shadow targets
  now include the thirteen JavaScript repositories the backtests cover, and its docs describe the
  Claude team and the `ANTHROPIC_API_KEY` secret. `shadow prepare` and `shadow collect` let
  agents such as Claude Code subagents do the work, as `backtest prepare` and `score` do; a live
  case's tests run only with `SANDBOX=docker`, which `issue-to-repro tool` enforces. The report
  says whether the reviewer accepted each test and labels JavaScript tests correctly.
- **JavaScript tests run the way the project runs them.** The sandbox follows the `test` script
  to the framework it calls and runs that one, with its `--config` file, in the time zone its
  scripts, CI or Dockerfile set (luxon runs in New York time; zod's `npm test` was ts-jest while
  vitest was also installed). A test that imports vitest where the project runs jest is rejected
  with a note. A test that uses dates or times runs once more in another zone (the project's
  others, then America/New_York, then UTC); a different result there makes it flaky, in the fix
  check too (luxon#665, zod#3246, run 10).
- **No catch-all errors.** The reproducer and reviewer rules forbid a bare `toThrow()`, a catch
  that passes on any error and an `instanceof Error ||` alternative, and the sandbox adds a note
  when a test has one. Where the reporter would take either a value or an error, the test asserts
  the value the project's own tests give for similar input (zod#5842, dayjs#1061, run 10).
- A report for a usage question counts as useful when it names the code, like a feature request's:
  nothing is missing for it to be settled (luxon#649, run 10).
- **A crash in ordinary documented use is tested by its result.** When the crashing code is use
  the docs or existing tests show working, no fix will throw a clearer error instead, so the test
  also asserts the documented result; a component test asserts what the page shows after the
  step and leaves out wrappers the failure does not need. jotai#297 (run 9) now drops StrictMode
  and waits for `count: 2`, and fails on a fix that only renames the error; zod#1001, zod#5675
  and zod#6220 still pass their real fixes.
- **A crash test also checks what every fix keeps.** The reproducer still asserts only that the
  reported crash is gone, not the value the reporter hopes for, but now also checks that input
  the library must reject is still rejected, or a result the docs or existing tests already show.
  zod#1001 (run 9) now asserts a `ZodError` instead of only "no `TypeError`"; zod#5675, the run 3
  case that led to the original rule, still passes the real fix.
- **A type error from an older ts-jest counts as the test failing.** ts-jest 27 prints a type
  error in the test file without the "TypeScript diagnostics" heading that newer versions add, so
  a type-level test that failed this way was counted as a run that could not load. zod#1406, lost
  in run 9 this way, now fails before the fix and passes with it.
- A JavaScript package whose own entry file needs a build (old redux points `main` at
  `lib/redux.js`) is built in the sandbox when a test cannot load it by name, then the test runs
  again. A JavaScript test with `// @ts-check` is type-checked like one with `expectTypeOf`. With
  both, the redux#3482 test written the way the reporter imports redux fails before the real fix
  and passes after it.
- A type-level test holds only the types and the assertion: no rendering, store or other runtime
  setup, and no compiler harness of its own (two of four edits in run 8's spot check).
- The reproducer bounds a hang, an endless re-render or a leak inside the test (a component
  that counts its renders and throws past a limit), so the test fails instead of timing out or
  running out of memory. jotai#304, lost in run 8 this way, now ends with a test the real fix
  confirms; jotai#1392 still runs out of memory before the bound is reached.
- The fix check now applies a fix's TypeScript declaration files (`index.d.ts`) along with its
  other source files. They had been dropped, so a test of a type bug failed on the real fix
  (redux#3482). A tsd type test (`*.test-d.ts`) now counts as a test file, not source. The
  `source_files` and `test_files` of 27 rows in five JavaScript datasets are updated to match.
- JavaScript test runs no longer set `CI`. immutable-js maps `import ... from 'immutable'` to an
  unbuilt `dist/` file when `CI` is set, so a test written the way its users import the library
  could not load. Watch mode stays off through `jest --ci` and `vitest run`.
- The triager labels a request to add an API, match another library or change only documentation
  as a feature request, even when its title reads like a bug (remeda#822). The reproducer gives up
  when an existing project test pins the behaviour the issue calls wrong (zod#4872), imports the
  code the way the reporter's example does (zod#4856), and asserts the inconsistency rather than
  one remedy when a fix could either reject an input or change the result (zod#6395); the
  reviewer checks the same.
- The fix check applies a fix's Node manifest and lockfile changes and reinstalls (remeda#719),
  removes files the fix deletes, and gives no verdict when the fix commit itself does not build.
- A test the team withdrew (the reproducer gave up after it, or the reviewer rejected it last) is
  recorded as `withdrawn`, not as a claim.
- Node checkouts use the patch release of the era's Node that was out at the commit's date, Node 12
  is available for old projects, and installs time out after 15 minutes.
- In vitest's typecheck mode, a failing type-only result makes its passing runtime twin not count
  (zod#5678).
- The reproducer's task shows an existing test's imports. A crash test asserts only that this
  crash is gone, checked by its error type or message. Type complaints are asserted as types.
  Report locations are bare paths.
- The reproducer keeps only what the failure needs from the reporter's example, and the reviewer
  rejects tests that carry more.
- **The agents are now a fixed team of Claude agents on the Claude Messages API**: triager,
  reproducer, reviewer (fresh context, can only reject sandbox-verified tests) and reporter. Google
  ADK, Gemini and the Gemini-embedding search are removed. Each agent has its own model and effort
  (`TRIAGER_MODEL`, `REPRODUCER_MODEL`, `REVIEWER_MODEL`, `REPORTER_MODEL`, `*_EFFORT`).
- The reporter fills a structured report (`submit_report`): outcome, headline, code locations,
  what was tried, what is missing and up to three questions, each tied to a cause. The comment is
  rendered in code (`report.py`), with its heading and test taken from the pipeline, so a model
  cannot upgrade an outcome.
- Triage labels a concrete wrong result as a bug even when it is phrased as a question; support
  for a new Python or dependency version and changes to a project's own tests are feature requests.
- The reproducer and reviewer refuse tests that pin whole output the issue does not spell out.
- Zero-setup environments: Python version by commit date, dependencies pinned to releases before
  the commit, test extras and dependency groups from several formats, fixes for old commits.
- The sandbox never counts a pytest crash as a reproduction.
- The webhook service only offers a test for posting if the reviewer accepted it, and shadow runs
  record the team's triage label and the reviewer's decision.

### Added
- A spot check of 20 confirmed tests, each reviewed as a maintainer would: 16 committable as
  written, 4 need a small edit, none wrong ([`results/team-opus/spot-check.md`](results/team-opus/spot-check.md)).
- `backtest estimate`: the team's API cost and model time for agent-run cases, rebuilt from
  their recorded steps. On the backtest: about $0.27 and 4 minutes per issue at the median
  ([`results/team-opus/cost-and-time.md`](results/team-opus/cost-and-time.md)).
- One-step install for any repository: copy `examples/issue-to-repro.yml` and add an
  `ANTHROPIC_API_KEY` secret. A maintainer comments `/repro` on an issue to run the team (result on
  the workflow run page, nothing posted) and `/repro post` to post it. The reusable workflow keeps
  the key and write access in separate jobs; `action check | run | comment` are its CLI steps.
- Backtest on 106 fixed issues from 9 Python projects with every agent on Claude Opus 5.5
  ([`results/team-opus/`](results/team-opus/README.md)): 70 of 72 claimed tests confirmed by the
  real fix, 70 of 106 issues verified, 106 of 106 checkouts set up with no config, and every
  report for an issue with no test claimed names the code and what is missing.
- `backtest prepare`, `backtest score`, `backtest review-prompt`, `backtest report-prompt` and
  `tool`: run the cases with agents that call the tools through the CLI.
- `backtest report` counts useful reports for issues with no test claimed (product bar 4) and
  leaves token and latency columns blank when they were not recorded.
- [`docs/PRODUCT.md`](docs/PRODUCT.md): who the tool is for, five quality bars and the roadmap.
- Dev-team agents in `.claude/agents/`: a researcher (notes in `docs/research/`) and an
  implementer that assigns the next work to the right agent.
- `demo run` / `demo report`: run the agents on filed issues whose bugs have reference fixes, and
  check each reproduction fails on the shipped code and passes with the fix. A demo repository,
  [issue-to-repro-demo](https://github.com/learn-dumboo24/issue-to-repro-demo), has four planted
  bugs and one feature request; on Gemini 3.1 Flash-Lite all four bugs were verified and the
  feature request got no test ([`results/demo-flash-lite.md`](results/demo-flash-lite.md)).
- `bench export` / `bench verify`: turn verified reproductions into benchmark tasks (issue text,
  buggy commit, fail-to-pass test, the maintainers' fix as a patch) and re-prove each one without
  any model. [`bench/click.jsonl`](bench/click.jsonl) has 10 tasks from Click, all re-verified;
  a CI workflow re-proves them in the Docker sandbox. Datasheet in
  [`bench/README.md`](bench/README.md).

- `shadow run` / `shadow report`: run the agents on recent open bug reports of real projects and
  keep the results for review, posting nothing. Issues are picked by age, labels and whether the
  report contains code; runs refuse to start outside the Docker sandbox. A manually started
  workflow runs it on GitHub Actions, with the model key and the write token in separate jobs.
- `list_open_issues`: the newest open issues of a repository, pull requests left out.
- The first shadow run and its review (`results/shadow/`): 5 claimed reproductions on Click,
  Jinja and attrs; 1 correct as written, 2 half right, 1 invalid, 1 premature; none shared.
- The second shadow run and its review: on the same 6 issues after the changes below, 3 of 5
  claimed reproductions are correct as written (was 1).
- The third shadow run and its review: 2 new issues, 1 correct and 1 invalid (a Windows-only,
  intermittent bug the agents could not reproduce, so they tested an invented detail).
- `shadow run --skip-tried DIR`: skip issues found in earlier results; the workflow passes
  `results/shadow`, where reviewed runs are kept.
- Backtest report and dashboard: a 95% Wilson interval for precision, since a few claims cannot
  show 100%.
- README: scope and limitations, and how the project compares with related work.

### Changed
- `prepare_worktree`: the worktree-and-venv step of `prepare_checkout`, now shared with
  `bench verify`.
- Sandbox: a test file in which some tests fail and others pass is now `invalid`, with a note
  for the agents; every test must fail because of the bug. The 10 benchmark tasks still pass.
- Agent instructions, from the shadow review: keep the reporter's module-level code at module
  level, assert only behaviour the issue states as expected, and label "is this intended?"
  reports as `question`.
- README: the precision claim now gives the interval and the runs with false claims that the fix
  check rejected.
- Agent instructions, from the third review: write no test for bugs the sandbox cannot reproduce
  (another operating system, hardware, network, or intermittent) and never test how the code is
  written; the verifier rejects mocked-internals tests.
- Shadow targets: Flask and more-itertools added.
- Ruff no longer formats `results/`: code blocks in run outputs must stay as produced.

### Fixed
- **Monorepo tests run from their own package.** When the root only depends on the test
  framework and a package configures its own run (TanStack Form's react-form, with jsdom and a
  setup file), the test runs from that package, and the workspace packages it needs are built
  first. The measurement's one miss, TanStack/form#2238, now runs: the team's test fails before
  the fix and passes with it.
- Setup failures from the open bugs run:
  - a pnpm lockfile 9.0 with no pin is tried with pnpm 9, then 10, then 11 (Preact Signals needs
    11), and a lockfile no pnpm takes frozen gets an install that may update it;
  - a `packageManager` pin for another tool no longer stops pnpm (zod's main pins nub), and
    workspaces listed only in package.json get a `pnpm-workspace.yaml`;
  - a test that cannot find a module builds the unbuilt workspace packages it depends on first,
    in dependency order (TanStack Form's React tests load form-core by name);
  - one project that cannot be set up no longer stops a shadow batch, parallel prepares no longer
    race on the Node download, and setup errors keep the end of the output, where the cause is.
- jest starts with the Node flags the project's `test` script uses, such as
  `--experimental-vm-modules`, also from `yarn node ... $(yarn bin jest)` and `NODE_OPTIONS`
  (jotai#1812 could not load). jest runs with `--no-cache`, so a run after the fix never reuses
  what ts-jest compiled before it (zod#1246).
- A test file that fails to compile because it uses a test runner global it never declares
  (`expect` without jest's types) is invalid, not a reproduction.
- Each reviewer sees what earlier reviewers of the same issue asked for, and is told not to undo
  it without saying why (jotai#568, where a later review dropped the right test).
- `backtest prepare` prepares a case again when its checkout has been deleted, instead of
  reporting it as ready (#41). The test is the one `/repro` wrote for the issue.
- Coverage is off in every Python reproduction (`-p no:cov`, and pytest-cov's options taken out
  of `addopts`): pytest-cov wrote `.coverage` into the checkout, which the Docker sandbox mounts
  read-only, so every run failed. The rehearsal of #41 found this.
- A Python project whose pytest `addopts` name a plugin its test environment lacks (`--cov`
  without pytest-cov) no longer fails every test run: the run is repeated without just those
  options, and the output says so. A project's `dev` dependency group is installed when it has no
  test group. The first live `/repro` on this repository hit this.

## [0.5.0] - Phase 5: Observability

### Added
- `backtest run --trace FILE`: OpenTelemetry spans as JSON lines, covering ADK's agent, model
  (with token usage) and tool spans plus each case's prepare / agents / fix-check stages.
  Credential-like attributes are dropped and long values truncated.
- `trace report`: per-agent model calls, tokens, model and tool time; per-case stage times; the
  slowest model calls. On a free-tier run it showed one model call taking 111s for 1,149 input
  tokens (overload retries), which the results alone could not reveal.
- `dashboard`: a self-contained HTML page (`docs/index.html`) comparing runs (verified, precision,
  tokens, p50/p95, cost per verified fix), a per-case grid, the retrieval benchmark and a traced
  run's per-agent breakdown. Light and dark themes; works on phones.

### Changed
- Exporting traces to Google Cloud Trace moves to Phase 6, where Cloud Run's service account
  authenticates without a key file.

## [0.4.0] - Phase 4: Retrieval, model providers and cost control

### Added
- Semantic code retrieval: AST chunks (functions, methods, class headers), `gemini-embedding-2`
  vectors cached on disk by content hash, a cosine index, and a rate limiter that keeps embedding
  requests under the per-minute quota.
- `retrieval benchmark`: keyword (BM25) vs semantic vs hybrid search, scored on whether each
  surfaces the files the real fix changed. On 31 Click issues, semantic search ranks the right
  file first 87% of the time vs 52% for keyword search (MRR 0.92 vs 0.70).
- `semantic_search_tool` for the retriever (`RETRIEVAL=semantic`); embedding failures come back as
  an error result so the agent falls back to keyword search.
- `MODEL_PROVIDER=anthropic`: Claude via ADK's `AnthropicLlm` and the official Anthropic SDK.
- `BACKTEST_MAX_USD`: a run-wide spend cap from published prices; each result records its
  estimated cost.
- Cross-model results on the same 12 Click cases: Gemini 3.1 Flash-Lite 8/12, Claude Haiku 5.5
  9/12 (≤ $0.11), Claude Sonnet 5.5 0/1 on the case both missed.

### Found
- `pallets/click#3403` is not reproducible as filed: the issue's snippet already behaves as the
  reporter asked at the buggy commit. On the 9 reproducible bug reports, Haiku verified 9/9.
- Semantic retrieval did not measurably change end-to-end reproductions on Click (one run, 12
  cases); see `results/click-haiku-semantic.md`.

### Fixed
- `gemini-embedding-2` merged a plain list of strings into one embedding; texts are now sent as
  separate `Content` items, with a count check.
- A setting named `anthropic_base_url` was filled from a sandbox's own `ANTHROPIC_BASE_URL`; it is
  now `CLAUDE_API_BASE_URL`.

## [0.3.0] - Phase 3: Docker sandbox

### Added
- `SANDBOX=docker`: reproduction tests run in a container with no network, as `nobody` with all
  capabilities dropped and `no-new-privileges`, on a read-only filesystem with read-only mounts,
  under memory/CPU/process limits and an in-container timeout. Containers left behind after a
  host-side timeout are force-removed. `SANDBOX=local` remains the default for development.
- Checkouts for the docker sandbox are built on uv's standalone Python (`PYTHON_INSTALL_DIR`),
  so nothing is installed inside the container.
- Real-container integration tests (`pytest -m docker`) and a "Docker sandbox" CI job: a bug
  reproduces, the network is unreachable, the checkout is read-only.
- A live backtest in the sandbox (`results/click-docker.md`): 2 of 3 verified; the third was a
  model error rejected by the real-fix check.

### Fixed
- Inside `uv run`, uv returned the active project venv instead of the standalone Python; the
  lookup now ignores `VIRTUAL_ENV` and refuses interpreters outside the install dir.

## [0.2.0] - Phase 2: Backtest harness

### Added
- `dataset build`: mines commits that close exactly one issue and change both source and tests,
  and freezes each issue's title and body as JSONL. Built in CI from `datasets/sources.json`;
  `datasets/click.jsonl` has 36 cases from `pallets/click`.
- Per-case checkouts: a git worktree at the buggy commit with its own uv virtualenv.
- `backtest run`: replays cases offline on the frozen issue text and scores each one against the
  real fix. A reproduction is *verified* only if the agents' test fails before the fix and
  passes after it. Per-case limits on model calls and tokens; results append and resume.
- `backtest report`: verified rate, precision, outcomes, tokens, p50/p95 latency, models used,
  and a per-step trace of every agent action.
- `read_file` tool for agents, with checkout path checks and a 200-line limit.
- **First results:** 8 of 10 Click bug reports verified on `gemini-3.1-flash-lite`, precision
  89%, both feature requests correctly left alone (`results/click-flash-lite.md`).

### Changed
- Agents run as a fixed `SequentialAgent` pipeline (retriever → classifier → repro_loop →
  reporter). Model-driven hand-offs ended runs early or looped to the call limit.
- The retriever's tool calls are capped in code (`RETRIEVER_MAX_TOOL_CALLS`, default 8): on
  click#3362, 30 → 17 model calls and 212k → 71k tokens with the same verified result.
- Gemini calls retry 429/5xx with exponential backoff; transient failures rerun on resume.

### Fixed
- Sandboxed test runs disable bytecode caching: a same-size source edit within the same second
  ran from a stale `.pyc` and made a genuine fix look ineffective.

## [0.1.0] - Phase 1: Foundation

### Added
- ADK agent hierarchy: coordinator delegating to retriever, classifier and a
  reproducer/verifier self-reflection loop (`LoopAgent`), on Gemini 3.8 Flash.
- Reproduction runner that accepts a test only if it fails, for a real reason, on every
  run: import, fixture and collection errors are *invalid*; mixed results are *flaky*.
- Keyword code search and a GitHub issue reader, restricted to a workspace directory.
- CI on every push and pull request: ruff lint and format check, strict mypy, pytest.
- Branch coverage gate at 90% (currently 92%).
- pre-commit hooks, Apache-2.0 license, contributing guide, security policy,
  issue forms and pull request template.
