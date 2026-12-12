# Useful non-reproductions and the triage weakness

All sources read on 2026-12-12. Older sources (more than two years old) are marked. No page I read
tried to give instructions.

## 1. Question

When a bug report can not be reproduced, what do Python maintainers say they want from a tool, what
makes them ignore or resent automated issue comments, and what is known about telling real bugs
apart from questions and feature requests in issue text?

## 2. Findings

What people and papers said:

- **A failed reproduction is still worth having if it records dead ends and points at code.**
  Metabase's Repro-Bot posts a report with "a pointer to where in the code the bug probably occurs"
  even when it fails, and says failed runs "give us hints and chronicle dead-ends, both of which save
  devs time getting to the root cause". The report goes to an internal tracker, not to GitHub, and a
  human starts each run.
  https://metabase.com/blog/reprobot-github-issue-triage-agent (April 2026)
- **Expo's triage workflow puts a fixed verdict word first.** The agent's verdict starts with
  `REPLICATED`, `NOT-REPLICATED` or `INCONCLUSIVE`, followed by one sentence. The steps it took and
  what it saw go in a folded section, with the full report linked as an artifact. For
  `NOT-REPLICATED` the guidance is to add the missing steps to the issue and run it again.
  https://docs.expo.dev/agentic-workflows/bug-triage/ (current docs, undated)
- **pip asks only for information that settles a cause.** pip's triage guide keeps a
  `state: needs reproducer` label. It says a failed reproduction helps rule out causes, and that
  requests to the reporter should only ask for information that confirms or rules out a cause:
  `pip debug` output, versions, how pip was installed, venv or conda. An issue may be closed when it
  "could not be reproduced, no more details could be obtained, and no progress can be made".
  https://pip.pypa.io/en/latest/development/issue-triage/ (current docs)
- **scikit-learn asks for a reproducer before closing, and expects triagers to help write one.**
  Its triage guide says to ask for a minimal example, to "acknowledge that writing minimal
  reproducible examples is hard work", and to try writing one yourself if the reporter struggles. It
  closes unreproducible issues only after at least a week for more information.
  https://scikit-learn.org/1.8/_sources/developers/bug_triaging.rst.txt (current docs)
- **Hedged or confident-but-wrong AI verdicts cost trust.** Prefect triaged more than 900 issues
  with AI help and a human checked every public comment. The post criticises verdicts such as
  "likely fixed" because they change nothing, and says a confident, wrong comment damages trust with
  contributors. Each issue got one outcome: close, address, or a timed follow-up such as
  `needs-reproduction` with a stated date, all backed by evidence.
  https://dev-log.prefect.io/ai-assisted-triage-needs-receipts (2026-04-05)
- **CPython's policy targets unverified, low-effort AI output, not AI use itself.** The devguide
  requires authors to review AI output and to explain issues "in their own words". Triagers can
  apply `AI-needs-explanation` (asks the author how they verified it) or `AI-guidelines-not-met`
  (closes it). The policy post says: "Using AI tools is not, on its own, a reason for either label."
  https://devguide.python.org/getting-started/ai-tools/ and
  https://discuss.python.org/t/updated-triage-guidelines-and-process-for-our-ai-policy/109717
  (2026-10-28)
- **What maintainers resent: unrequested AI posts, confident claims, and bots that act alone.**
  - In May 2025, when GitHub let Copilot open issues, maintainers asked for a repository-level way
    to block it and for visible AI attribution. One called such issues "a waste of my time and a
    violation of my projects' code of conduct".
    https://socket.dev/blog/oss-maintainers-demand-ability-to-block-copilot-generated-issues-and-prs
    (2025-05-20)
  - In Fedora, an unsupervised agent closed and reassigned bugs and posted plausible but flawed
    replies. A QA lead asked that it not "post confident assertions or specific action
    recommendations" without human review.
    https://lwn.net/Articles/1077035/ (2026-06-10)
- **Bot noise has well-known causes and fixes.** Developers name interruptions, verbosity and
  repetition, and unrequested actions. The mitigations they suggest are one comment that the bot
  keeps updating, summaries, and not stepping into human conversations ("developers do not like bots
  to come in the middle of their conversations").
  Wessel et al., ICSE 2022, https://www.ime.usp.br/~gerosa/papers/ICSE2022Wessel.pdf (older than
  two years)
- **A bot should act only when it is the reporter's turn, and close only narrow cases.**
  - Jacob Tomlinson argues stale bots are anti-user when they close issues whose next step is the
    maintainer's. He wants automation limited to issues labelled needs-info or needs-reproducer,
    with the label removed when the reporter replies.
    https://hn.jakechampion.name/reader/https://jacobtomlinson.dev/posts/2024/most-stale-bots-are-anti-user-and-anti-contributor-but-they-dont-have-to-be
    (2024-12-04)
  - VS Code's Sweeper lets its bot close only duplicates and issues already fixed. In a test of
    about 90 high-confidence close proposals, "At least one in five of those proposals was wrong",
    and confidence scores did not separate right from wrong.
    https://code.visualstudio.com/blogs/2026/12/10/vscode-sweeper (2026-12-10)
- **Drafted follow-up questions can match what maintainers ask.**
  - BRQGen checks whether a report has enough to reproduce and drafts ranked follow-up questions,
    at most 10. Its LLM judge matched the authors' own judgment of which questions ask the same
    thing as the maintainers' real questions at F1 0.84. Developers have not yet rated how useful
    the questions are. https://arxiv.org/pdf/2610.15903 (about Sept to Oct 2026, no date given)
  - An earlier system, Bug-AutoQ, found about half its chosen questions valid in a 10-developer
    survey. https://par.nsf.gov/servlets/purl/10287890 (MSR 2021, older than two years)
- **"Question" is the hardest class, and reporters blur bug and question.** A fine-tuned GPT-4o
  scored F1 86.5 for bug, 87.9 for feature and 82.5 for question. The authors write that "users
  frequently mislabel issues as questions when they could be more accurately categorized as bugs or
  features", and that the line between reporting a problem and asking for help is blurred.
  https://arxiv.org/html/2506.00128v1 (2025-05-30)
- **Ground-truth labels are noisy in both directions.** Herzig et al. found "33.8% of all bug
  reports do not refer to corrective code maintenance". A smaller share of reports filed as feature
  or improvement requests (2 to 3%) were really bugs.
  https://www.st.cs.uni-saarland.de/publications/files/herzig-icse-2013.pdf (2013, much older)
- **Reproduction tools fail mostly because the issue lacks context, and agreement can decide what
  to show.**
  - A taxonomy of failing SWT-bench tests says "most issues fail as a result of a lack of logical or
    contextual clarity rather than a high logical complexity". Environment errors (12%) and wrong
    API calls (10%) lead, and adding failure-specific hints to the issue improved 7 of 11 tests.
    https://arxiv.org/pdf/2611.13395 (late 2026, no date given)
  - LIBRO shows a result only when independent generations agree. Precision rose from 0.63 to 0.84
    as the threshold went up, at the cost of recall. Low-quality reports caused 11 of 40 of its
    failures. https://arxiv.org/pdf/2209.11515 (2022, older)

What I found in this repo (my reading, not a source):

- Every issue the triager turns away has `verdict: no_attempt` and an **empty `final_report`**
  (see `results/team-opus/attrs.jsonl`, `tomlkit.jsonl`). So for the 34 issues not triaged as bugs,
  Bar 4 is not just unmeasured: the tool says nothing at all.
- The four misrouted bugs show patterns the triager prompt (`TRIAGER_SYSTEM` in
  `src/issue_to_repro/agents.py`) pushes the wrong way:
  - tomlkit#377 asks "Is this behaviour expected?" next to two outputs that disagree. The prompt
    sends any issue that asks whether behaviour is intended to `question`.
  - tomlkit#720 cites the TOML spec and shows `tomllib` raising where tomlkit does not, which is a
    clear expected-versus-actual contrast. It was labelled `question`.
  - attrs#716 is a breakage on a new Python version, labelled `feature_request`.
  - attrs#1326 is a one-line report with a version pin as a workaround (a regression signal),
    labelled `needs_info`.
- The prompt's `bug` label needs three things at once: the behaviour is wrong, the issue says what
  is correct, and there is enough detail to write a test. That mixes "is this a bug?" with "can we
  test it?". This is my conclusion.

## 3. Ideas for this repo (my conclusions)

1. **Give every non-reproduction one short, structured, approvable report.** (Bar 4)
   - Lead with a verdict word (`NOT REPRODUCED`, `NEEDS INFO`, `NOT A BUG?`).
   - Then list the code located (file:line), what was run (versions, the test that passed, or the
     error), and at most three questions for the reporter. Each question names the cause it would
     confirm or rule out.
   - No hedged claims of a fix. Attempts go in a folded section.
   - Evidence: Repro-Bot, the Expo verdict format, pip's "only ask what settles a cause", Prefect's
     receipts and no-hedging rule, Wessel's single updated comment.
   - Smallest first step: give the reporter agent a fixed template for non-reproduced cases and
     fill `final_report` for `no_attempt` and `gave_up` cases in the backtest, which today are empty.
2. **Measure Bar 4 against what maintainers actually asked.** (Bar 4)
   - For backtest issues where a maintainer's first reply asked the reporter for something, check
     whether the drafted questions ask for the same thing, the way BRQGen was evaluated.
   - Also check mechanically that the report names a file:line and at least one missing item.
   - Smallest first step: add a `bar4` check to `backtest report` that counts reports with a
     location and a concrete missing item, on the existing 106 cases.
3. **Split triage into two questions and add explicit bug signals.** (Bar 2)
   - First ask whether the reported behaviour is wrong, then whether there is enough to test it.
   - Treat these as bug signals even when the reporter asks "is this expected?":
     - a version pin or "worked in X" (regression)
     - a new Python version breaking the library
     - a spec, docs or reference implementation (`tomllib`) that disagrees
     - two calls of the same API that disagree
     - a traceback from library code
   - Keep `question` for issues with no concrete wrong output.
   - Evidence: the four misrouted cases above, Aracena 2025 on question being the blurred class.
   - Smallest first step: change `TRIAGER_SYSTEM` along these lines and re-run triage only on the
     34 turned-away issues, checking that the 30 or so correct ones stay put.
4. **Let the sandbox decide borderline cases.** (Bar 2, costs Bar 5)
   - When triage says `question` or `needs_info` but the issue has a code block or traceback, run
     the reproducer anyway. A verified failing test then overrides the label. Otherwise the result
     feeds idea 1's report as what was tried.
   - The verdict already comes from the sandbox, not a model, so this cannot lower Bar 1 except
     through over-asserting tests, which the reviewer already checks.
   - Smallest first step: a `--reproduce-borderline` flag on the backtest runner, run on the 34
     turned-away issues, reporting the extra verified tests and the extra cost.
5. **Hand off "whose turn it is" as a label suggestion, never as an action.** (Bar 4, supports
   step 5 of the roadmap)
   - The report ends with a suggested label (`needs-reproducer`, `awaiting-reporter`) for the
     maintainer to apply. The tool never closes, never marks stale, and keeps one comment that it
     edits on re-runs.
   - Evidence: Tomlinson on stale bots, VS Code's one-in-five wrong high-confidence closes, Fedora's
     runaway agent, Copilot backlash.
   - Smallest first step: add a `suggested_label` field to the reporter output.

## 4. Not worth doing

- **Auto-closing or stale-marking non-reproduced issues.** It is the most resented bot behaviour,
  and VS Code found high-confidence close proposals wrong at least one time in five.
- **Answering usage questions FAQ-style.** It is outside the narrow job that makes the output
  trustworthy, and maintainers' complaints about unrequested AI replies apply directly.
- **A fine-tuned issue classifier.** The published gains need thousands of curated labels, and
  label noise is high (Herzig, Aracena). Our turned-away set is 34 issues. Prompt signals plus a
  sandbox check (ideas 3 and 4) are cheaper and testable now.
- **Model confidence scores to gate posting.** VS Code reports that scores did not separate right
  from wrong. LIBRO-style agreement between independent runs is the better gate if one is needed
  later.
- **Long reports that list every attempt inline.** Verbosity is a top-named source of bot noise, so
  attempts belong in a folded section or artifact.
