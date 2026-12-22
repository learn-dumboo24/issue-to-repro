# issue-to-repro

[![CI](https://github.com/learn-dumboo24/issue-to-repro/actions/workflows/ci.yml/badge.svg)](https://github.com/learn-dumboo24/issue-to-repro/actions/workflows/ci.yml)
[![License: Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-blue.svg)](LICENSE)

**Turns GitHub bug reports into verified failing tests, so maintainers stop spending their
time reproducing issues.**

A new issue comes in. A team of Claude agents reads it, finds the relevant code, decides whether
it is a reproducible bug, and writes the smallest test that fails because of it. The test runs
several times in a sandbox, and a second agent with a fresh context checks it against the issue.
The maintainer gets either a ready-to-commit failing test, or a report that names the code
involved, what was tried and what is missing to reproduce it. A maintainer approves anything
before it is posted.

**On 106 fixed issues from 9 Python projects, with every agent on Claude Opus 5.5: 70 of 72
claimed tests are confirmed by the maintainers' real fix (97%), 70 of 106 issues end with a
verified test (66%), and all 106 checkouts ran with no setup. Estimated cost and time: about
$0.27 and 4 minutes per issue at the median.** On JavaScript and TypeScript projects
(vitest and jest), the last ten runs of about 50 new issues each: 263 of 294 claimed tests
confirmed by the real fix (89%; 97%, 87%, 85%, 78%, 95%, 100%, 97%, 79%, 89%, 87%) and 469 of 497
checkouts ran with no setup. The latest, run 12, is on three projects new to the team (React Hook
Form, Redux Toolkit and TanStack Form) and jotai: 34 of 39 claims confirmed (87%) and 34 of 39 bugs
with a verified test; two of the five misses come from the dataset, not the tests. Of 20 of its
tests reviewed, **9 are correct as written, 11 need a small edit and none is wrong**; 16 of 20 are
correct leaving out one style issue, components built without JSX, which the tool has since
addressed. Run 11, the first with the 5.6 models, had 33 of 37 confirmed and 16 of 20 correct as
written. One test that nearly copies the maintainers' own is left out of these counts.

**Measured on 10 fixed issues it had never seen** (jotai, TanStack Form and cattrs), the shipped
models cost **$0.37 and took 2 minutes per issue at the median**, and the real fix confirmed all 9
tests they claimed ([details](results/measured/README.md)).

**Not met yet:** 95% of claimed tests correct as written (91% on the fix check over runs 7 to 12,
and 9 of 20 on the last review; no review by a person alone has been done yet). Runs 9 to 12 were
reviewed by Sanket Jha, with Claude. On 25 open bugs with no fix yet, the team claimed 20 tests but
only 2 were worth offering, mostly because it did not read the issues' comments; it does now.
[Results and what went wrong](results/team-opus/README.md) ·
[JavaScript results](results/team-javascript/run-12/README.md) ·
[Cost and time estimate](results/team-opus/cost-and-time.md) ·
[Product bars and roadmap](docs/PRODUCT.md)

## The agent team

```
triager      reads the issue, finds the code, labels it   tools: search_code, read_file
   │         bug / question / feature / duplicate / needs-info
   ▼ (bugs only)
reproducer   writes the smallest failing test, runs it    tools: search_code, read_file, run_reproduction
   ▲ │
   │ ▼
reviewer     fresh context; can reject a verified test    tools: read_file, try_fix
   │         (rejection goes back to the reproducer)
   ▼
reporter     fills a structured report                    tool: submit_report
```

| Agent | Default model | Why |
|---|---|---|
| Triager | Claude Sonnet 5.6, low effort | Reading and labelling |
| Reproducer | Claude Opus 5.6, high effort | The hard part: a minimal test that fails for the reported reason |
| Reviewer | Claude Opus 5.6, high effort | Catches tests that assert invented behaviour, mock internals or pin output the issue never stated |
| Reporter | Claude Sonnet 5.6, low effort | Fills fields; the comment itself is rendered in code |

The results below up to run 10 were measured with every agent on Claude Opus 5.5; JavaScript runs 11
and 12 ran every agent on Opus 5.6. The shipped mix (Sonnet 5.6 triager and reporter) has run live, on
this repository's own #41, but has not been backtested as a whole.

The order is fixed in code (`team.py`), not chosen by a model. **The verdict never comes from a
model**: the sandbox decides whether a test reproduces, the reviewer can reject a test the sandbox
verified but never accept one it did not, and the comment's heading and test come from those facts,
so the reporter cannot upgrade an outcome.

**How a reproduction is verified** (`src/issue_to_repro/tools/sandbox.py`): the test runs
`REPRO_RUNS` times (default 3). Import errors, missing fixtures, collection errors and "no tests"
count as an *invalid* test, not a reproduction. Mixed pass/fail results count as *flaky*. Only a
test that fails on every run is *reproduced*.

## Quick start

```bash
uv sync
uv run pytest               # never calls a model or the network
uv run issue-to-repro reproduce owner/name#123 --checkout workspace/name --dry-run
```

To run the agents for real, set `ANTHROPIC_API_KEY` (see `.env.example`), clone the target repo
under `workspace/`, and drop `--dry-run`. Each agent's model and effort can be changed with
`TRIAGER_MODEL`, `REPRODUCER_MODEL`, `REVIEWER_MODEL`, `REPORTER_MODEL` and the matching
`*_EFFORT` settings.

## Use it on your repository

**Try it on your own fixed issues first.** Copy
[`examples/issue-to-repro-trial.yml`](examples/issue-to-repro-trial.yml) to `.github/workflows/`
and run it from the Actions tab. With `max_usd` left empty it picks your newest fixed issues (10 by
default) and shows what a run would cost on your key, about $0.37 an issue at the median, without
spending anything. Run it again with `max_usd` set to your limit, and the run page shows, for each
issue, whether the team wrote a test that fails before your fix and passes with it, the same check
as the backtests. It stops before any issue that could take the spend past your limit, and posts
nothing.

Then, to use it on new issues, copy [`examples/issue-to-repro.yml`](examples/issue-to-repro.yml) to `.github/workflows/` and add an
`ANTHROPIC_API_KEY` repository secret. Then, on any issue, someone with write access comments:

- `/repro` to run the agent team on the issue. The test runs in the Docker sandbox on GitHub's
  runner, and the result (the failing test, or the report on why there is none) appears on the
  workflow run page. **Nothing is posted.** The comment gets 👀 when the run starts and 🚀 when the
  result is ready.
- `/repro post` to post that result on the issue, with a line saying who asked for it.

A verified test also comes marked as an expected failure (a strict `xfail`, `test.failing` or
`test.fails`), in a folded section, so you can commit it before the bug is fixed: it keeps CI green
now and fails once a fix lands. It is shown only after it passed in the sandbox on the current
code. On 172 confirmed backtest tests, all 114 that could be marked passed before the fix and failed
with the real fix ([details](results/expected-failure/README.md)).

The workflow ([`.github/workflows/repro.yml`](.github/workflows/repro.yml)) keeps the Claude key and
write access in separate jobs: the job that holds the key has a read-only token and posts nothing,
and the jobs that can write run no code from the repository. Comments from people without write
access, and comments on pull requests, are ignored.

## Zero setup

The target repository needs no config. For each checkout the tool picks a Python version that fits
the commit's date, installs the project and its test dependencies with uv (Poetry, Hatch, PDM,
setuptools and flit backends; extras and dependency groups from `pyproject.toml`, `setup.cfg`,
`tox.ini` and requirements files), pins dependencies to releases from before the
commit, and repairs the usual breakage of old commits on new tools. On the backtest, all 106
checkouts built and ran a test.

A JavaScript or TypeScript checkout (a `package.json` and no Python project files) gets the Node
version the project pins (`.nvmrc`, `engines`, `devEngines`) or the LTS of the commit's era,
downloaded into `NODE_INSTALL_DIR`, and an install from its own lockfile with npm, pnpm or yarn,
with install scripts turned off. Tests run with the project's own vitest or jest and a JSON
reporter, so the verdict is read from counts. In a monorepo whose root names no test runner, a test
runs from the nearest workspace package that does. All 50 JavaScript checkouts installed and ran a
test.

## Sandbox

Reproductions run the target repository's own code, so they run in a container
(`SANDBOX=docker`; `local` is the default for development on trusted repos):

| Control | Setting |
|---|---|
| Network | none (`--network none`) |
| User | `nobody`, all capabilities dropped, `no-new-privileges` |
| Filesystem | read-only root, read-only mounts of the checkout and interpreter, 64 MB `/tmp` |
| Resources | 1 GB memory, 1 CPU, 256 processes (configurable) |
| Time | in-container `timeout`; a container left behind is force-removed |

Nothing is installed inside the container. The checkout's virtualenv is built beforehand (with
network access, by trusted code) on uv's standalone Python, and both are mounted read-only at the
same paths. A JavaScript test runs the same way with the standalone Node, from a copy of the
checkout in a 512 MB `/tmp` whose `node_modules` entries link back to the read-only checkout,
because test runners write caches next to the code. CI checks the isolation with real containers (`uv run pytest -m docker`).

Issue text is untrusted input: every agent is told to treat it as data, and no tool runs commands
taken from it.

## Backtesting

The backtest replays bugs that were already fixed and checks the agents' tests against the real
fix:

1. **Dataset** (`datasets/`): `issue-to-repro dataset build` mines commits that close exactly one
   issue and change both source and tests, and freezes each issue's title and body (comments are
   left out because they often reveal the fix). CI builds datasets from `datasets/sources.json`.
2. **Run**: for each case, a git worktree at the buggy commit gets its own virtualenv; the agents
   see only the frozen issue text and the checkout, with the git history hidden.
3. **Score**: a case is a *verified reproduction* only if the agents' test fails on the buggy
   commit **and passes once the real fix is applied**.

```bash
git clone --filter=blob:none https://github.com/pallets/click workspace/_sources/click
uv run issue-to-repro backtest run --dataset datasets/click.jsonl \
  --source workspace/_sources/click --out results/click.jsonl --limit 10
uv run issue-to-repro backtest report --results results/click.jsonl --title "Click backtest"
```

Runs are capped per case (`BACKTEST_MAX_LLM_CALLS`, `BACKTEST_MAX_TOKENS`) and per run
(`BACKTEST_MAX_USD`, an upper-bound estimate from published prices), append to the results file,
and resume where they stopped. The report counts verified reproductions with a confidence interval,
and how many reports for issues with no test claimed name the code and what is missing. Each
confirmed test is also compared with the test the fix commit added: one that repeats it in long
runs the issue does not show may be recalled rather than worked out, and the report counts it
apart (`backtest overlap` adds this to an older results file).

The same cases can also be run by agents that call the tools through the CLI:
`backtest prepare` sets up each case, `tool` runs one agent tool against a case directory, and
`backtest score` scores what the agents left there.

### Results

| Run | Issues | Claimed | Confirmed by the real fix | Verified of all issues |
|---|---|---|---|---|
| Opus 5.5 team, current rules ([details](results/team-opus/README.md)) | 106 (9 repos) | 72 | 70 (97%) | 66% |
| Opus 5.5 team, first rules | 106 (9 repos) | 66 | 64 (97%) | 60% |
| Opus 5.6 team, JavaScript and TypeScript, run 12 ([details](results/team-javascript/run-12/README.md)) | 50 (4 repos, 3 new) | 39 | 34 (87%) | 68% |
| Opus 5.6 team, JavaScript and TypeScript, run 11 ([details](results/team-javascript/run-11/README.md)) | 50 (3 repos) | 37 | 33 (89%) | 66% |
| Opus 5.5 team, JavaScript and TypeScript, run 10 ([details](results/team-javascript/run-10/README.md)) | 50 (5 repos) | 29 | 23 (79%) | 46% |
| Opus 5.5 team, JavaScript and TypeScript, run 9 ([details](results/team-javascript/run-9/README.md)) | 49 (4 repos) | 29 | 28 (97%) | 57% |
| Opus 5.5 team, JavaScript and TypeScript, run 8 ([details](results/team-javascript/run-8/README.md)) | 50 (5 new repos) | 28 | 28 (100%) | 56% |
| Opus 5.5 team, JavaScript and TypeScript, run 7 ([details](results/team-javascript/run-7/README.md)) | 47 (7 repos) | 22 | 21 (95%) | 45% |
| Opus 5.5 team, JavaScript and TypeScript, run 6 ([details](results/team-javascript/run-6/README.md)) | 50 (7 repos) | 27 | 21 (78%) | 42% |
| Opus 5.5 team, JavaScript and TypeScript, run 5 ([details](results/team-javascript/run-5/README.md)) | 50 (7 repos) | 20 | 17 (85%) | 34% |
| Opus 5.5 team, JavaScript and TypeScript, run 4 ([details](results/team-javascript/run-4/README.md)) | 50 (6 repos) | 31 | 27 (87%) | 54% |
| Opus 5.5 team, JavaScript and TypeScript, run 3 ([details](results/team-javascript/run-3/README.md)) | 50 (5 repos) | 32 | 31 (97%) | 62% |
| Opus 5.5 team, JavaScript and TypeScript, run 2 ([details](results/team-javascript/run-3/README.md)) | 50 (7 repos) | 40 | 35 of 39 (90%) | 70% |
| Opus 5.5 team, JavaScript and TypeScript, run 1 ([details](results/team-javascript/README.md)) | 50 (7 repos) | 37 | 33 (89%) | 66% |

Earlier versions of the project ran a different pipeline on Gemini models; those results stay in
[`results/`](results/) and the [CHANGELOG](CHANGELOG.md).

### Tracing and dashboard

`backtest run --trace spans.jsonl` records OpenTelemetry spans (each case's prepare, agents and
fix-check stages). `trace report --trace spans.jsonl` breaks them down per stage.
`issue-to-repro dashboard` renders runs side by side as HTML
([published dashboard](https://learn-dumboo24.github.io/issue-to-repro/)).

## Benchmark tasks

Every verified reproduction is also a reusable eval task: the issue as filed, the buggy commit, a
test that fails there, and the maintainers' fix that makes it pass. `bench export` writes them;
`bench verify` re-proves each one from scratch, with no model, and CI does the same in the Docker
sandbox. [`bench/click.jsonl`](bench/click.jsonl) has 10 tasks from Click, all re-verified; the
[datasheet](bench/README.md) covers the fields, how to evaluate a fixing agent, and the
limitations.

## Shadow mode and the GitHub App

`shadow run` tries the agents on recent open bug reports of real projects and keeps the results
for review; **nothing is posted**. Targets are Click, Jinja, Flask, attrs, Typer and
more-itertools. A person checks each reproduction before it is offered to the maintainers
([`shadow/README.md`](shadow/README.md)). Three shadow runs on the earlier pipeline gave 12 claimed
reproductions, reviewed in [`results/shadow/`](results/shadow/); their lessons (no test for bugs the
sandbox cannot reproduce, no tests of internals, keep the reporter's code layout) are rules in the
current agents. The next shadow run is on the Claude team. `serve` runs a webhook service for a
comment-only GitHub App: it drafts a comment and posts it only after a maintainer adds the
approval label.

## Scope and limitations

- **Python projects tested with pytest, and JavaScript or TypeScript projects tested with vitest
  or jest** (including monorepos). Bugs that need services, networks, browsers, GUIs or a
  particular operating system are out of reach of the sandbox; they end as `setup_error`,
  `invalid` or `not_reproduced`.
- **Public repositories only.**
- **The trust number is checked against real fixes, and by review only on samples.** A test that
  the fix makes pass can still assert less than it should. 20 confirmed tests from each of
  JavaScript runs 9, 10, 11 and 12 were reviewed by Sanket Jha, with Claude: 18, 16, 16 and 9 are
  correct as written, 2, 3, 4 and 11 need a small edit, and 0, 1, 0 and 0 are wrong. No review by a
  person alone has been done yet.
- **The triage rules were adjusted on the same backtest issues**, so the reach gain from the
  current rules is an upper bound until it holds on new issues.
- **Contamination:** fixed issues are public, so models may have seen them, maintainers' tests
  included. In JavaScript run 9 the test for jotai#2168, an issue with no code in it, matched the
  maintainers' own test almost word for word, title and variable names included. It is left out
  of the counts, and `backtest overlap` now flags any confirmed test that repeats long runs of the
  maintainers' new test code that the issue does not show; of 281 confirmed tests so far, it flags
  only that one. Shadow mode uses open issues, which no model can have seen fixed.

## How this compares

Writing a reproduction test from an issue is an active research area, with benchmarks such as
SWT-Bench and TDD-Bench Verified, and general coding agents write tests while fixing issues. The
results above are not comparable to published benchmark scores; that would need a run on their
task sets. This project focuses on what surrounds the model:

- **Nothing unverified is claimed.** The verdict comes from the sandbox; a backtest result counts
  only if the real fix makes the test pass, and the report shows the confidence interval.
- **Useful when it fails.** A non-reproduction names the code, what was tried and what is missing,
  with at most three questions for the reporter, each tied to a possible cause.
- **Built for untrusted input:** issue text is treated as data, tests run in a locked-down
  container, and live issues are refused outside it.
- **A maintainer approves every comment**, and shadow mode posts nothing.

## License

Apache-2.0. See [LICENSE](LICENSE).
