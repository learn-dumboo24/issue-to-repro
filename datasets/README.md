# Backtest datasets

Each `<name>.jsonl` file is a frozen list of past bug fixes, built from `sources.json` by the
**Build datasets** workflow (`.github/workflows/datasets.yml`) using
`issue-to-repro dataset build`. One line per case:

- the issue's title and body, as written by its reporter (comments are left out because they
  often reveal the fix)
- `base_commit`: the buggy parent; `fix_commit`: the commit that closed the issue
- `source_files` / `test_files` changed by the fix; the fix's tests are the ground truth

Datasets are committed so every backtest runs on exactly the same inputs. To add a repository,
add it to `sources.json`; the workflow runs on push and uploads the files as an artifact.

## Known issues

- **pallets/click#3403 is not reproducible as filed.** The issue's snippet already prints the
  behaviour the reporter asked for (`enable_xyz = False` with no arguments) at the buggy commit,
  and the real fix changes it to `True` to respect `default=True`. A test that follows the issue
  text cannot fail before the fix and pass after it. Results keep the case for transparency;
  read reproduction rates as "of the cases reproducible as filed" where this matters. Gemini 3.1
  Flash-Lite, Claude Haiku 5.5 and Claude Sonnet 5.5 all failed it; Sonnet's verifier rejected
  its own test for exactly this reason.

## Added for run 12 (Dec 22, 2026)

`react-hook-form`, `redux-toolkit` and `tanstack-form`, mined from fixes since 2022 with the
same `dataset build` logic, with issue and pull request text read through GitHub search.
TanStack Form issues #2317, #2254 and #2238 were used by the cost measurement
(`results/measured/`), so they are not new to the team.

**Corrected after run 12.** Mining now takes a fix's follow-up commits that name the same issue
within 30 days (not backports or reverts), and leaves out issues labelled as not a bug, such as
"work as designed". In `react-hook-form`, six cases now end at their follow-up commit (#8584,
#10139, #11910, #12665, #13618, #13844), and #12235 is left out, so the file has 218 cases. Run
12 used the file as it was before; its figures stay as measured.
