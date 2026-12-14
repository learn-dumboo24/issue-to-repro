"""Find past bug fixes in a repository's git history.

A usable case is a non-merge commit whose message closes exactly one issue ("Fixes #123") and
that changes both source and test files. Many projects squash-merge pull requests, so the commit
names only its pull request ("Fix x (#456)") and the pull request's text closes the issue; a
caller can pass `resolve_pr` to follow that link. Its parent is the buggy base; the commit itself is the
fix, and the tests it adds are the ground truth for whether a reproduction is genuine.
"""

import re
import subprocess
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

ISSUE_REF = re.compile(r"\b(?:fix(?:e[sd])?|close[sd]?|resolve[sd]?)\s*:?\s+#(\d+)", re.IGNORECASE)
PR_REF = re.compile(r"\(#(\d+)\)\s*$")  # a squash merge's subject ends with its pull request
TEST_PREFIXES = ("tests/", "test/")
NON_SOURCE_PREFIXES = ("docs/", ".github/", "CHANGES", "CHANGELOG", "README")
SOURCE_SUFFIXES = (".py", ".js", ".mjs", ".cjs", ".jsx", ".ts", ".mts", ".cts", ".tsx")
JS_TEST_FILE = re.compile(r"\.(test|spec)(-d)?\.[cm]?[jt]sx?$")  # -d: a tsd type test
RECORD_SEP, FIELD_SEP = "\x1e", "\x00"
LOG_FORMAT = "%H%x00%P%x00%cI%x00%s%x00%b%x1e"  # git expands %x00 / %x1e to the separators


@dataclass(frozen=True)
class FixCommit:
    issue_number: int
    fix_commit: str
    base_commit: str
    committed_at: str
    subject: str
    source_files: tuple[str, ...]
    test_files: tuple[str, ...]


def find_fix_commits(
    repo_dir: str | Path,
    since: str = "2019-01-01",
    resolve_pr: Callable[[int], int | None] | None = None,
) -> list[FixCommit]:
    """Return one fix commit per issue (the earliest), oldest first.

    `resolve_pr` maps a pull request number to the one issue it closes, or None; it is asked only
    about commits that close no issue themselves and change both source and test files.
    """
    log = _git(
        repo_dir,
        "log",
        "--no-merges",
        "--reverse",
        f"--since={since}",
        f"--format={LOG_FORMAT}",
    )
    found: dict[int, FixCommit] = {}
    for record in log.split(RECORD_SEP):
        if not record.strip():
            continue
        sha, parents, committed_at, subject, body = record.strip("\n").split(FIELD_SEP)
        if len(parents.split()) != 1:
            continue  # a merge: no single buggy base
        issues = {int(n) for n in ISSUE_REF.findall(f"{subject}\n{body}")}
        pr = PR_REF.search(subject) if not issues and resolve_pr else None
        if len(issues) != 1 and not pr:
            continue  # ambiguous (several issues) or no issue at all
        source, tests = split_changed_files(_changed_files(repo_dir, sha))
        if not (source and tests):
            continue
        issue = (
            issues.pop()
            if issues
            else (resolve_pr(int(pr.group(1))) if pr and resolve_pr else None)
        )
        if issue is None or issue in found:
            continue  # no linked issue, or a cherry-pick or follow-up: keep the first fix
        found[issue] = FixCommit(issue, sha, parents, committed_at, subject, source, tests)
    return list(found.values())


def is_test_path(path: str) -> bool:
    parts = path.split("/")
    return (
        path.startswith(TEST_PREFIXES)
        or "__tests__" in parts
        or any(p in ("test", "tests") for p in parts[:-1])  # packages/x/test/...
        or bool(JS_TEST_FILE.search(path))
    )


def split_changed_files(paths: list[str]) -> tuple[tuple[str, ...], tuple[str, ...]]:
    """Split paths into (source files, test files); docs and changelogs are dropped.

    A TypeScript declaration file (index.d.ts) is source: in a JavaScript package it is where the
    types live, and a fix to a type bug may change nothing else (redux#3482)."""
    tests = tuple(p for p in paths if is_test_path(p))
    source = tuple(
        p
        for p in paths
        if p.endswith(SOURCE_SUFFIXES)
        and not is_test_path(p)
        and not p.startswith(NON_SOURCE_PREFIXES)
    )
    return source, tests


def _changed_files(repo_dir: str | Path, sha: str) -> list[str]:
    out = _git(repo_dir, "diff-tree", "--no-commit-id", "--name-only", "-r", "-z", sha)
    return [p for p in out.split("\0") if p]


def _git(repo_dir: str | Path, *args: str) -> str:
    done = subprocess.run(
        ["git", "-C", str(repo_dir), *args], check=True, capture_output=True, text=True
    )
    return done.stdout
