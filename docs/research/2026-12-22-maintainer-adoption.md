# What would make maintainers adopt issue-to-repro

All sources read on 2026-12-22. Sources more than two years old are marked. No page I read tried
to give instructions. Findings already in
[2026-12-12-useful-non-reproductions-and-triage.md](2026-12-12-useful-non-reproductions-and-triage.md)
(Metabase Repro-Bot, Expo, Prefect, CPython's policy, the Copilot backlash, Fedora, Wessel ICSE 2022,
stale bots, VS Code's one-in-five wrong closes, BRQGen, issue classification) are not repeated.

## 1. Question

What makes open-source maintainers install, keep or remove comparable bots, GitHub Apps and AI
triage tools (trust, noise, cost, setup, permissions, reactions to AI-written comments and tests),
and what does that say issue-to-repro should build next? Also: should the two unbuilt Dec 12 ideas
(reproducing borderline triage cases, suggesting a label) be built now?

## 2. Findings

What people, projects and papers said:

- **The teams that run AI triage at scale keep the agent read-only and review its output in a
  queue, outside the issue thread.**
  - Next.js built an agent that researches whether an issue can be closed, read-only outside its
    sandbox; maintainers reviewed a "Close Queue" on a dashboard and closed 1,462 issues in about
    three weeks. "Most reviews came down to reading the summary and checking the sources the agent
    had already gathered." They also write that "A failed reproduction alone is not enough to
    recommend closing", and their wider Maintainer Agent includes separate reproduction and
    end-to-end test agents. https://nextjs.org/blog/how-we-closed-1500-github-issues (2026-09-04)
  - VS Code's Sweeper never comments or labels by itself: engineers review verdicts on an internal
    page and "Apply & close" posts under their own account with a 🤖 prefix. It was rolled out in
    stages (propose only in June, a second review in August, bot closes in late October), and a
    nightly run over 150 to 250 issues "costs less than $100".
    https://code.visualstudio.com/blogs/2026/12/10/vscode-sweeper (2026-12-10)
  - Ubuntu's AI triage add-on writes a daily report per bug (status, analysis, suggested reply,
    sometimes a patch) and reports token use per bug; "these commands **never** write anything to
    Launchpad or any other destination". Its own known issues: it cannot yet reproduce bugs.
    https://discourse.ubuntu.com/t/ai-assisted-triage-of-ubuntu-package-bugs-on-launchpad/92232
    (2026-11-19)
- **The one public-posting reproduction pipeline I found works because the reporter verifies.**
  Astro's triagebot-action runs reproduce, diagnose, verify and fix agents in turn, driven by issue
  labels, reproducing from the reporter's own reproduction repository; the reporter tries a preview
  build and a PR opens only if they confirm. Open issues fell from over 200 to about 30. The team
  feared bot replies would feel impersonal and say "That did not happen". It was "not an instant
  success": a fix repeatedly broke an untested condition.
  https://blog.cloudflare.com/astro-issue-triage/ (2026-08-04). The New Stack reports only Astro
  runs it in production so far: https://thenewstack.io/cloudflare-astro-triage-bot/ (2026-08-04)
- **Unrequested automated comments get switched off; tools that survive were measured first.**
  - Django disabled automated reviews on PRs and tickets with its Triage and Review team, because
    they "tend to add noise and increase the review burden".
    https://forum.djangoproject.com/t/disabled-automated-reviews-in-the-django-repo/44531
    (2026-03-16)
  - A study of 31,073 CodeRabbit reviews in 239 repositories found 36.4% accepted and 56.3%
    rejected; 58% of rejections were invalid suggestions. https://www.alphaxiv.org/abs/2607.03316.md
    (2026, data to 2025-09-30)
  - Lychee's maintainer kept CodeRabbit after a one-month trial in which they counted its 290
    findings (15% useless, 13% wrong assumptions) and concluded it was "not just spamming useless
    comments". https://lycheeorg.dev/2025-09-13-code-rabbit/ (2025-09-13)
- **Bots are kept when they are easy to tune and pause, and dropped over noise and doubt.**
  - Interviewed maintainers found bots easy to install but hard to tailor: "it is not easy to
    adjust the configuration to your needs"; they asked for opt-in designs and an easy pause.
    https://users.ime.usp.br/~gerosa/papers/CSCW2021Wessel.pdf (CSCW 2021, older)
  - 11.3% of studied projects dropped Dependabot; developers configured it to cut notifications,
    and its compatibility scores were "too sparse" to ease suspicion of its updates.
    https://arxiv.org/abs/2206.07230v3 (2022 to 2023, older)
  - Filippo Valsorda argued Dependabot's false positives "reduce security by causing alert
    fatigue" and wants checks that see whether the flawed code is reached.
    https://tollbit.theregister.com/2026/02/24/github_dependabot_noise_machine (2026-02-24)
- **Maintainers merge AI-written tests that are strong and follow the project's conventions.**
  - Of 12 LLM-generated tests submitted to SciPy, pandas and Qiskit, 8 were merged and 2 rejected,
    both on whether the test would catch future bugs ("this particular test is not very strong");
    3 of 12 drew requests to use the project's own test utilities.
    https://arxiv.org/pdf/2601.10942 (2026-01-16)
  - Meta's TestGen-LLM kept only tests that cleared build, pass and coverage filters, and engineers
    accepted 73% of its recommendations. https://arxiv.org/abs/2402.09171 (2024-02-14, older)
  - Generated regression tests often encode the bug: 8% to 17% passed on faulty code and failed on
    the fix, and 37% to 57% of those asserted that an exception is raised.
    https://arxiv.org/pdf/2610.11835 (2026, no exact date)
- **A reproduction is easiest to use when it arrives as something to commit or run, not text.**
  - Sentry's `repro` skill opens a PR with a minimal reproduction and run instructions, and is
    built to give up when setup is too complicated; the team keeps a human in the loop over bot
    noise. https://blog.sentry.io/ai-bug-reproduction/ (2026-06-08)
  - Paul Ganssle commits failing tests for known bugs as strict `xfail`: "Using `xfail` lets you
    accept the contribution of regression tests before the feature is implemented."
    https://blog.ganssle.io/articles/2021/11/pytest-xfail.html (2021, older). Jest has
    `test.failing` (https://jestjs.io/docs/api) and Vitest `test.fails`
    (https://v2.vitest.dev/api/), so the same works in JavaScript (current docs).
- **GitHub's own agent workflows set the baseline for setup and permissions.** GitHub Agentic
  Workflows keep the agent away from write tokens ("the agent requests actions through structured
  output, and separate permission-controlled jobs execute permitted requests"), cap comments at one
  by default, and install a triage workflow with one command (`gh aw add-wizard
  githubnext/agentics/issue-triage`). Its gallery has no reproduction or failing-test workflow.
  https://github.github.com/gh-aw/reference/safe-outputs/ and
  https://github.github.com/gh-aw/gallery/ai-issue-triage/ and https://github.github.com/gh-aw/gallery/
  (current docs). Elastic's Bug Hunter files a report only "when the bug is concretely confirmed",
  and most runs end with nothing filed.
  https://elastic.github.io/ai-github-actions/workflows/gh-agent-workflows/bug-hunter (current docs)
- **Security reviews now check how a workflow is pinned and what an app may write.**
  - GitHub lets admins require full-SHA pinning (https://github.blog/changelog/2025-08-15-github-actions-policy-now-supports-blocking-and-sha-pinning-actions/,
    2025-08-15), and Kubernetes enforced it from April 2026: "pin all actions to 40-character commit
    SHA hashes". https://groups.google.com/a/kubernetes.io/g/DEV/c/gvwLzCBx-hA (2026-04-16)
  - A user of the all-contributors app asked: "Why does it need write access to code, issues, &
    discussions?" https://www.github.com/all-contributors/all-contributors/issues/773 (2024-01-19,
    answered 2025-10-09)
  - GitHub's advice to maintainers: audit authorized apps, since dropped tools leave them behind,
    and "keep what lowers the maintainer burden, shut off what becomes noise".
    https://github.blog/open-source/maintainers/your-contributors-are-ai-first-now-is-your-project/
    (2026-08-12)
- **A model key is a known adoption barrier, and free maintainer plans do not cover CI keys.**
  - "Requiring contributors or even casual users to bring their own large language model (LLM) key
    stops adoption in its tracks." https://github.blog/ai-and-ml/llms/solving-the-inference-problem-for-open-source-ai-projects-with-github-models/
    (2025-07-23)
  - Anthropic's Claude for Open Source gives a six-month subscription, not API credits, for
    individual use only (https://www.anthropic.com/claude-for-oss-terms, current terms). OpenAI's
    Codex for OSS adds API credits for "maintainer automation" (https://developers.openai.com/codex/codex-for-oss,
    current page).
- **Results on a workflow run page are not private on a public repository.** Viewing run logs
  needs read access and a signed-in account, "including for public repositories"
  (https://docs.github.com/en/enterprise-server@3.19/actions/how-tos/monitor-workflows/use-workflow-run-logs),
  and artifacts can be downloaded by "People who are signed into GitHub and have read access"
  (https://docs.github.com/en/enterprise-server@3.20/actions/how-tos/manage-workflow-runs/download-workflow-artifacts).
  On a public repository every signed-in user has read access (my conclusion).

What I found in this repo (my reading, not a source):

- `/repro` runs only after a maintainer chooses an issue, so the maintainer has already done the
  first read that `docs/PRODUCT.md` names as the costly step. The Action saves setup and
  reproduction, not the read. Every large adopter above runs over many issues and reviews a queue.
- `examples/issue-to-repro.yml` calls `repro.yml@main` with `tool_ref: main` and passes the
  caller's `ANTHROPIC_API_KEY` to it. A repo or org that requires SHA pinning, or a security-minded
  maintainer, will stop here.
- `action.summary()` and `ActionResult` carry no cost or time, although the team tracks both per
  agent.
- The README says "Nothing is posted" after `/repro` but not that the run page and `result.json`
  are readable by any signed-in GitHub user on a public repository.
- `run_team` reproduces only when the triage label is `bug`, even when a maintainer asked with
  `/repro`.

## 3. Ideas for this repo (my conclusions), best first

1. **A trial on the maintainer's own fixed bugs before they trust it.** (Bar 1, measured per repo;
   Bar 2)
   - A maintainer runs one command on their repository; the tool mines its last 10 or so fixed bug
     issues, runs the team on the code before each fix, checks each test against the real fix, and
     writes one summary: reproduced, confirmed by the fix, cost. Nothing is posted.
   - Evidence: Lychee adopted CodeRabbit only after counting a month of its findings; Dependabot's
     sparse compatibility evidence fed suspicion; VS Code ran propose-only for months first; the
     CodeRabbit study's 56% rejection rate is the prior a maintainer brings to any AI bot. Our own
     numbers vary by repository (Python 97%, JavaScript runs 79% to 100%), so a project-level
     number is more convincing than ours.
   - Smallest first step: a `workflow_dispatch` input on `repro.yml` (`trial: 10`) that runs the
     existing `dataset build` and `backtest run` on the calling repository and writes
     `backtest report` to the step summary. Note in the summary that fixed issues may be in the
     model's training data.
2. **Hand over the test in a form a maintainer can commit today.** (Bar 1, "as written")
   - With the posted result, include the test as an expected failure in the project's own test
     layout: `@pytest.mark.xfail(strict=True, reason="<issue url>")`, `test.failing` in Jest,
     `test.fails` in Vitest. It keeps CI green now and fails on purpose when the bug is fixed,
     telling the fixer to drop the marker. Offer it as a patch in a folded section, not a PR.
   - Evidence: maintainers merged 8 of 12 AI tests but pushed back on strength and on project test
     utilities (ChaCo); Sentry, OpenHands and Astro deliver reproductions as branches or PRs;
     Ganssle's strict-xfail practice; our own run 10 AI-assisted review found the edits a maintainer
     would make were mostly about the project's runner and conventions.
   - Smallest first step: generate the marked version for each confirmed test in the backtest and
     check in the sandbox that it passes on the code before the fix and fails with the real fix.
     Report how many do both; post it only once that holds.
3. **A batch review queue instead of one command per issue.** (Bar 5 in practice: time saved
   per maintainer hour)
   - A scheduled or manual run over the newest open issues that have no result yet, capped by
     count and spend, writing one table (issue, verdict word, test or missing item, cost) to the
     run summary. Posting stays per issue with `/repro post`.
   - Evidence: Next.js's Close Queue, VS Code's review page with one-click apply, Ubuntu's daily
     report, Metabase's internal tracker: every team running this at scale reviews a queue, and
     each gives the human the evidence already gathered.
   - Smallest first step: a `workflow_dispatch` input `queue: 5` that picks the five newest open
     issues without a result, runs the existing job on each and concatenates their summaries.
     Ship only with idea 4's visibility note.
4. **Pass a security review at install.** (Bar 3: zero setup includes passing the org's rules)
   - Tag releases and change the example to `repro.yml@<full sha> # vX.Y` with a matching
     `tool_ref`, so it works under SHA-pinning policies and Dependabot can bump it.
   - Say in the README and the run summary that results are readable by any signed-in GitHub user
     on a public repository, and refuse issues with a security label or `security` in the title,
     pointing to the project's private reporting channel.
   - List in the README each permission each job holds and why (the split already exists; it is
     the answer to the all-contributors question before anyone asks it).
   - Evidence: GitHub's SHA-pinning policy, Kubernetes enforcement, the all-contributors permission
     question, GitHub's advice to audit apps, GitHub docs on log and artifact access.
   - Smallest first step: tag `v0.1.0`, pin the example to its SHA, and add the visibility line.
5. **Show the cost of every run.** (Bar 5)
   - Add model cost and minutes to `ActionResult` and one line to the run summary ("$0.23, 2.7
     minutes, Opus for the reproducer"), and an optional `max_cost_usd` input that stops a run.
   - Evidence: GitHub calls a bring-your-own key a barrier that "stops adoption in its tracks";
     VS Code and Ubuntu both report cost or tokens per run; the claude-code-action billing
     confusion (https://github.com/anthropics/claude-code-action/issues/1053, undated) shows
     maintainers cannot see what a key is spending.
   - Smallest first step: copy the per-agent cost the team already tracks into `ActionResult` and
     print it in `summary()`.

## 4. Not worth doing

- **Running on every new issue and posting without a maintainer's command.** Astro does it, but
  with the reporter as verifier and a team that owns the tool. Django switched automated reviews
  off, and the CodeRabbit study rejects more than half of comments. Idea 3 gets the coverage
  without the noise.
- **Opening a pull request with the failing test.** It needs `contents: write` and
  `pull-requests: write`, the permission scope people question, and a failing test would break
  CI. A strict expected-failure patch in the comment (idea 2) does the job with the permissions
  the Action already has.
- **Running on maintainers' free Claude subscriptions instead of an API key.** The Claude for Open
  Source terms limit it to individual use, so a shared CI job may break them. Not worth the risk
  to users.
- **A hosted GitHub App that pays for the model.** It removes the key, but puts the cost on us and
  asks maintainers for broad app permissions; the Action keeps the key and write access in the
  maintainer's hands. Revisit only if trials (idea 1) show the key is what stops people.
- **Repackaging as a GitHub Agentic Workflows gallery entry now.** One-command install is
  attractive, but the verdict must come from our own sandbox and fix check; first see whether
  gh-aw can run our Docker sandbox unchanged.

## 5. The two unbuilt ideas from Dec 12

- **(a) Run the reproducer when triage is borderline: build it now, in the Action only.** When a
  maintainer types `/repro`, they have already judged the issue worth trying, so turning it away at
  triage throws that judgement away for a saving of about $0.20. The verdict still comes from the
  sandbox, and Next.js's point that a failed reproduction alone settles nothing means a
  non-reproduction here costs no trust. Limit it to `question` and `needs_info` with a code block
  or traceback; keep `feature_request` and `duplicate` out, since run 4's feature request triaged
  as a bug produced a wrong test. Measure first: Python's final rules turned away 26 of 106 fixed
  issues and JavaScript run 10 turned away 13 of 50, so a `--reproduce-borderline` backtest on
  those shows the extra verified tests, any extra misses and the cost.
- **(b) Suggest a label: not now.** Labeling is the one part of triage with free, one-command
  alternatives (gh-aw's issue triage, GitHub's AI assessment labeler, which runs only when a
  maintainer applies a label), and repository label names differ, which brings back the
  configuration burden maintainers name as the hurdle (Wessel). The verdict word at the top of the
  report already says whose turn it is. Revisit if trial or queue users ask for it.

## 6. What I could not check

- No independent maintainer feedback on Astro's, Next.js's or VS Code's bots beyond the teams'
  own posts; Dosu's numbers (Superset, https://preset.io/blog/dosu-apache-superset-revolutionizing-developer-experience-through-ai-powered/,
  2025-07-10) are self-reported by a company close to the project, so I left them out of the
  findings.
- Whether GitHub's SHA-pinning policy applies to reusable workflows as well as actions; the
  changelog does not say.
- No public data on how often maintainers remove AI triage bots; the removal evidence is single
  projects (Django) and older bot studies.
