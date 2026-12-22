"""Flag a confirmed test that nearly copies the maintainers' own test for the fix.

Fixed issues are public, so a model may have seen the maintainers' test. A test that repeats long
runs of it, beyond what the issue itself shows, may be recalled rather than worked out from the
issue, so it is weaker evidence that the team can reproduce a bug it has never seen. Only code the
fix commit added counts: the test files as they were before the fix were in front of the agents.
"""

import re
import subprocess
from dataclasses import dataclass
from difflib import SequenceMatcher
from pathlib import Path

from .dataset import Case

TOKEN = re.compile(r"[A-Za-z_$][\w$]*|\d+(?:\.\d+)?|[^\s\w;,]")
COPY_RUN = 12  # tokens shared with the maintainers' test; shorter runs are common idioms
ISSUE_RUN = 6  # tokens shared with the issue text count as taken from the issue
NEAR_COPY_SHARE = 0.6  # of the test's tokens
NEAR_COPY_RUN = 100  # tokens in one unbroken copied run
# Calibrated on 281 confirmed tests (211 JavaScript from runs 2 to 9, 70 Python): only jotai#2168,
# which run 9's AI-assisted review found matches the maintainers' test almost word for word, reaches either limit
# (0.86 and 131). The next highest are 0.52 (zod#6397) and 60 (jotai#114, a repository idiom).


@dataclass(frozen=True)
class Overlap:
    share: float  # of the test's tokens, in runs copied from the maintainers' new test code
    longest: int  # the longest such run, in tokens

    @property
    def near_copy(self) -> bool:
        return self.share >= NEAR_COPY_SHARE or self.longest >= NEAR_COPY_RUN


def tokens(code: str) -> list[str]:
    """Code tokens with comments dropped and quote style ignored."""
    code = re.sub(r"/\*.*?\*/", " ", code, flags=re.DOTALL)
    code = re.sub(r"(?m)(^|\s)(//|# ).*$", r"\1", code)  # JavaScript and Python line comments
    return TOKEN.findall(code.replace("'", '"').replace("`", '"'))


def added_code(base: str, fix: str) -> str:
    """The lines of `fix` not in `base`, ignoring whitespace, quote style and trailing ; or ,.

    A fix that also reformats a test file (valtio#554 rewrote all 510 lines) adds no code here
    for the reformatting alone."""

    def key(line: str) -> str:
        return re.sub(r"[\s;,]", "", line).replace("'", '"').replace("`", '"')

    base_keys = [key(line) for line in base.splitlines()]
    fix_lines = fix.splitlines()
    fix_keys = [key(line) for line in fix_lines]
    kept: set[int] = set()
    for block in SequenceMatcher(None, base_keys, fix_keys, autojunk=False).get_matching_blocks():
        kept.update(range(block.b, block.b + block.size))
    return "\n".join(line for i, line in enumerate(fix_lines) if i not in kept and fix_keys[i])


def overlap(test_code: str, issue_text: str, maintainers_code: str) -> Overlap:
    """How much of `test_code` repeats `maintainers_code` in long runs not found in the issue."""
    ours = tokens(test_code)
    if not ours:
        return Overlap(0.0, 0)
    from_issue = _covered(ours, tokens(issue_text), ISSUE_RUN)
    copied = _covered(ours, tokens(maintainers_code), COPY_RUN)
    hits = [c and not i for c, i in zip(copied, from_issue, strict=True)]
    longest = run = 0
    for hit in hits:
        run = run + 1 if hit else 0
        longest = max(longest, run)
    return Overlap(round(sum(hits) / len(ours), 2), longest)


def maintainer_overlap(repo_dir: str | Path, case: Case, test_code: str) -> Overlap:
    """`overlap` against the test code the case's fix commit added, read from `repo_dir`."""
    added = [
        added_code(_show(repo_dir, case.base_commit, path), _show(repo_dir, case.fix_commit, path))
        for path in case.test_files
    ]
    return overlap(test_code, f"{case.issue_title}\n{case.issue_body}", "\n".join(added))


def _covered(ours: list[str], theirs: list[str], run: int) -> list[bool]:
    covered = [False] * len(ours)
    if theirs:
        for block in SequenceMatcher(None, ours, theirs, autojunk=False).get_matching_blocks():
            if block.size >= run:
                covered[block.a : block.a + block.size] = [True] * block.size
    return covered


def _show(repo_dir: str | Path, commit: str, path: str) -> str:
    """The file at `commit`, or "" where it does not exist (a test file the fix created)."""
    result = subprocess.run(
        ["git", "-C", str(repo_dir), "show", f"{commit}:{path}"],
        capture_output=True,
        text=True,
        check=False,
    )
    return result.stdout if result.returncode == 0 else ""
