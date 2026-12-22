"""Agent tools. Each wrapper turns bad input into an explicit error result the model can act on,
instead of crashing the run; nothing is swallowed silently.

`TOOL_SCHEMAS` describes each tool to Claude; `call_tool` runs one by name. Logic stays in plain
functions (code_search, sandbox, github) so it is testable without any model.
"""

from collections.abc import Callable
from typing import Any

from .code_search import read_file, search_code
from .github import fetch_issue
from .sandbox import run_reproduction, try_fix


def _guard(fn: Callable[..., Any], *args: Any, **kwargs: Any) -> dict[str, Any]:
    try:
        return {"status": "ok", "result": fn(*args, **kwargs)}
    except (ValueError, OSError) as exc:  # bad input, missing checkout, network error
        return {"status": "error", "error": f"{type(exc).__name__}: {exc}"}


def fetch_issue_tool(repo: str, number: int) -> dict[str, Any]:
    """Fetch a GitHub issue. Args: repo as "owner/name", number as the issue number."""
    return _guard(fetch_issue, repo, number)


def search_code_tool(repo_dir: str, query: str) -> dict[str, Any]:
    """Search a checked-out repository for a keyword; returns matching file/line/text hits."""
    return _guard(search_code, repo_dir, query)


def find_code_tool(repo_dir: str, query: str) -> dict[str, Any]:
    """Rank the checkout's functions and classes by relevance to a description (BM25)."""
    from ..retrieval.search import find_code

    return _guard(find_code, repo_dir, query)


def read_file_tool(
    repo_dir: str, path: str, start_line: int = 1, end_line: int = 0
) -> dict[str, Any]:
    """Read numbered lines of a file in the checkout (at most 200 per call). `path` is relative to
    the checkout root; end_line 0 means "as far as the limit allows"."""
    return _guard(read_file, repo_dir, path, start_line, end_line or None)


def run_reproduction_tool(repo_dir: str, test_relpath: str, test_code: str) -> dict[str, Any]:
    """Write a test file into the checkout (test_issue_repro*.py for pytest, issue-repro*.test.js
    or .ts for vitest and jest) and run it several times. The verdict is "reproduced" only if it
    fails, for a real reason, on every run."""
    return _guard(run_reproduction, repo_dir, test_relpath, test_code)


def try_fix_tool(repo_dir: str, test_relpath: str, edits: list[dict[str, str]]) -> dict[str, Any]:
    """Apply a small fix to the code, run the existing reproduction test with it, then undo it."""
    return _guard(try_fix, repo_dir, test_relpath, edits)


def _schema(properties: dict[str, Any], required: list[str]) -> dict[str, Any]:
    return {
        "type": "object",
        "properties": properties,
        "required": required,
        "additionalProperties": False,
    }


_REPO_DIR = {"type": "string", "description": "Path of the checkout, as given in the task"}

TOOL_SCHEMAS: dict[str, dict[str, Any]] = {
    "find_code": {
        "name": "find_code",
        "description": (
            "Rank the checkout's functions and classes by how well they match a plain-language "
            "description of the behaviour (BM25). Returns file, line range and name for the best "
            "matches. Use it first to find where the reported behaviour lives."
        ),
        "input_schema": _schema(
            {
                "repo_dir": _REPO_DIR,
                "query": {"type": "string", "description": "Words describing the behaviour"},
            },
            ["repo_dir", "query"],
        ),
    },
    "search_code": {
        "name": "search_code",
        "description": (
            "Find an exact identifier or string in the checkout (case-sensitive substring). "
            "Returns file, line and text for each hit. The query is plain text, never a command."
        ),
        "input_schema": _schema(
            {"repo_dir": _REPO_DIR, "query": {"type": "string"}}, ["repo_dir", "query"]
        ),
    },
    "read_file": {
        "name": "read_file",
        "description": (
            "Read numbered lines of a file in the checkout, at most 200 per call. `path` is "
            "relative to the checkout root; end_line 0 reads as far as the limit allows."
        ),
        "input_schema": _schema(
            {
                "repo_dir": _REPO_DIR,
                "path": {"type": "string"},
                "start_line": {"type": "integer"},
                "end_line": {"type": "integer"},
            },
            ["repo_dir", "path", "start_line", "end_line"],
        ),
    },
    "run_reproduction": {
        "name": "run_reproduction",
        "description": (
            "Write a test file into the checkout and run it several times in the sandbox with the "
            "project's test runner. Python: pytest, file named test_issue_repro*.py. JavaScript "
            "or TypeScript: the project's vitest or jest, file named issue-repro*.test.js, "
            ".test.ts or .test.tsx. Returns the verdict: reproduced (every test fails on every run), "
            "not_reproduced, flaky, or invalid (import, syntax or collection errors, or some "
            "tests pass), with the failure output."
        ),
        "input_schema": _schema(
            {
                "repo_dir": _REPO_DIR,
                "test_relpath": {
                    "type": "string",
                    "description": (
                        "Path relative to the checkout, e.g. test_issue_repro_123.py or "
                        "test/issue-repro-123.test.ts"
                    ),
                },
                "test_code": {"type": "string", "description": "The whole test file"},
            },
            ["repo_dir", "test_relpath", "test_code"],
        ),
    },
    "try_fix": {
        "name": "try_fix",
        "description": (
            "Check a candidate test against a fix: apply a small change to the code under test, "
            "run the existing reproduction test with it in the sandbox, then undo the change. "
            "passes_with_fix is true when every run passes. A right test passes with a right "
            "fix; a test that still fails with it, or that also passes with a fix that leaves "
            "the reported bug in place, does not test the bug. Each edit replaces `old` (which "
            "must occur exactly once in the file) with `new`; the test file cannot be edited."
        ),
        "input_schema": _schema(
            {
                "repo_dir": _REPO_DIR,
                "test_relpath": {
                    "type": "string",
                    "description": "The candidate test's path, relative to the checkout",
                },
                "edits": {
                    "type": "array",
                    "items": _schema(
                        {
                            "path": {"type": "string", "description": "Source file to change"},
                            "old": {"type": "string", "description": "Exact text to replace"},
                            "new": {"type": "string", "description": "Text to put in its place"},
                        },
                        ["path", "old", "new"],
                    ),
                },
            },
            ["repo_dir", "test_relpath", "edits"],
        ),
    },
}

TOOL_FUNCTIONS: dict[str, Callable[..., dict[str, Any]]] = {
    "find_code": find_code_tool,
    "search_code": search_code_tool,
    "read_file": read_file_tool,
    "run_reproduction": run_reproduction_tool,
    "try_fix": try_fix_tool,
}


def call_tool(name: str, args: dict[str, Any]) -> dict[str, Any]:
    """Run one tool by name. Unknown tools and wrong arguments become error results."""
    fn = TOOL_FUNCTIONS.get(name)
    if fn is None:
        return {"status": "error", "error": f"unknown tool {name!r}"}
    try:
        return fn(**args)
    except TypeError as exc:  # missing or unexpected arguments from the model
        return {"status": "error", "error": f"bad arguments for {name}: {exc}"}
