import subprocess

import pytest

from issue_to_repro.backtest.mining import find_fix_commits, split_changed_files


def test_finds_only_unambiguous_fixes_with_source_and_tests(history):
    repo, base, fix = history
    cases = find_fix_commits(repo, since="2020-01-01")
    assert [c.issue_number for c in cases] == [12]
    case = cases[0]
    assert (case.fix_commit, case.base_commit) == (fix, base)
    assert case.subject == "Fix rounding"
    assert case.source_files == ("pkg/core.py",)
    assert case.test_files == ("tests/test_core.py",)


def test_since_filters_old_history(history):
    repo, _, _ = history
    assert find_fix_commits(repo, since="2021-01-01") == []


def test_split_changed_files():
    source, tests = split_changed_files(
        ["src/a.py", "tests/test_a.py", "docs/x.py", "CHANGES.rst", "setup.cfg", "test/b.py"]
    )
    assert source == ("src/a.py",)
    assert tests == ("tests/test_a.py", "test/b.py")


def test_reports_git_errors(tmp_path):
    with pytest.raises(subprocess.CalledProcessError):
        find_fix_commits(tmp_path)


def test_follows_a_squash_merge_to_the_issue_its_pull_request_closes(history):
    from conftest import commit

    repo, _, _ = history
    squash = commit(
        repo, "Fix parsing (#40)", {"pkg/core.py": "x = 7\n", "tests/test_core.py": "4"}
    )
    commit(repo, "Tidy (#41)", {"pkg/core.py": "x = 8\n", "tests/test_core.py": "5"})
    asked = []

    def resolve_pr(number):
        asked.append(number)
        return {40: 50}.get(number)

    cases = find_fix_commits(repo, since="2020-01-01", resolve_pr=resolve_pr)
    assert [c.issue_number for c in cases] == [12, 50]
    assert cases[1].fix_commit == squash
    assert asked == [40, 41]  # only commits that close nothing themselves


def test_a_follow_up_within_a_month_completes_the_fix(history):
    """react-hook-form#12665: a one-line commit named the issue, and a second commit five days
    later finished the fix. The fix check needs both; a backport or a revert keeps the fix."""
    from conftest import commit

    repo, base, _ = history
    later = commit(
        repo, "Finish rounding, fixes #12", {"pkg/util.py": "y = 1\n", "tests/u.py": "1"}
    )
    case = next(c for c in find_fix_commits(repo, since="2020-01-01") if c.issue_number == 12)
    assert (case.fix_commit, case.base_commit) == (later, base)
    assert case.subject == "Fix rounding"
    assert case.source_files == ("pkg/core.py", "pkg/util.py")
    assert case.test_files == ("tests/test_core.py", "tests/u.py")
    # react-hook-form#10734: the fix was reverted three weeks later; the revert is no follow-up.
    commit(repo, 'Revert "Finish rounding, fixes #12"', {"pkg/util.py": "", "tests/u.py": ""})
    case = next(c for c in find_fix_commits(repo, since="2020-01-01") if c.issue_number == 12)
    assert case.fix_commit == later
