"""The maintainer's report: rendered from the reporter's structured output and the pipeline facts.

The reporter agent fills in `submit_report` (agents.SUBMIT_REPORT). The Markdown is built here, in
code, so the verdict line and the test come from the pipeline, never from model text, and so a
report's usefulness can be checked without a model (`is_useful`).
"""

import re
from typing import Any

HEADINGS = {
    "reproduced": "REPRODUCED",
    "not_reproduced": "NOT REPRODUCED",
    "already_covered": "ALREADY COVERED",
    "not_a_bug": "NOT A BUG REPORT",
}

MISSING_TEXT = {
    "version": "the versions involved",
    "input": "the exact input or code that triggers it",
    "environment": "the environment (OS, runtime version, install method)",
    "steps": "the steps to trigger it",
    "expected_behaviour": "what the reporter expected instead",
    "intermittent": "how often it happens",
}

# The posted report is cut at this length (backtest.runner.MAX_REPORT_CHARS): the expected-failure
# version is left out rather than cut midway.
REPORT_LIMIT = 4_000

CODE_LOCATION = re.compile(r"[\w./-]+\.\w+(?::\d+(?:-\d+)?)?")


def code_language(path: str | None) -> str:
    """The Markdown fence language for a test file."""
    suffix = (path or "").rsplit(".", 1)[-1]
    return {"py": "python", "ts": "ts", "tsx": "tsx", "mts": "ts", "cts": "ts"}.get(suffix, "js")


def comment_line(path: str) -> str:
    return f"# {path}" if path.endswith(".py") else f"// {path}"


def run_command(path: str) -> str:
    return (
        f"python -m pytest {path}"
        if path.endswith(".py")
        else f"npx vitest run {path}` or `npx jest {path}"
    )


def expected_failure_section(path: str, code: str, note: str) -> str:
    """A folded section with the test marked as an expected failure, ready to commit now."""
    if not code.strip():
        return ""
    how = f" It is {note}." if note else ""
    return (
        "<details><summary>Commit it now, marked as an expected failure</summary>\n\n"
        "This version keeps your CI green while the bug is there and fails once a fix lands, so "
        f"whoever fixes it knows to remove the marker.{how} It passed in the sandbox on the "
        "current code.\n\n"
        f"```{code_language(path)}\n{comment_line(path)}\n{code.rstrip()}\n```\n\n</details>"
    )


def outcome_for(verified: bool, label: str | None) -> str:
    """The outcome the facts allow. The reporter cannot upgrade it."""
    if verified:
        return "reproduced"
    if label == "already_covered":
        return "already_covered"
    return "not_reproduced" if label == "bug" else "not_a_bug"


def render(
    report: dict[str, Any],
    *,
    verified: bool,
    label: str | None,
    test_path: str | None,
    test_code: str | None,
    tighten: str = "",
    expected_failure: str = "",
    expected_note: str = "",
) -> str:
    """Markdown for the maintainer. The heading and the test come from the facts. `tighten` is
    the reviewer's note on an either/or test: which assertion to tighten once a fix is chosen.
    `expected_failure` is the test marked as an expected failure, already run in the sandbox,
    which passes there on the current code; `expected_note` says how it is marked."""
    outcome = outcome_for(verified, label)
    heading = HEADINGS[outcome]
    if outcome == "not_a_bug" and label:
        heading += f" ({label.replace('_', ' ')})"
    lines = [f"**{heading}:** {report.get('headline', '').strip()}"]
    if verified and test_code:
        name = test_path or "test_issue_repro.py"
        lines += [
            "",
            f"```{code_language(name)}\n{comment_line(name)}\n{test_code.rstrip()}\n```",
            "",
            f"Run it with `{run_command(name)}`.",
        ]
        if tighten.strip():
            lines += ["", "**Once you choose a fix:** " + tighten.strip()]
        held = expected_failure_section(name, expected_failure, expected_note)
        if held and len("\n".join(lines)) + len(held) < REPORT_LIMIT - 1_000:
            lines += ["", held]
    locations = [loc for loc in report.get("locations", []) if loc.strip()]
    if locations:
        lines += ["", "**Code involved:** " + ", ".join(f"`{loc}`" for loc in locations)]
    if report.get("tried", "").strip():
        lines += ["", "**What was tried:** " + report["tried"].strip()]
    missing = [m for m in report.get("missing", []) if m in MISSING_TEXT]
    if missing and not verified:
        lines += ["", "**Missing to reproduce it:** " + "; ".join(MISSING_TEXT[m] for m in missing)]
    questions = report.get("questions", [])[:3]
    if questions and not verified:
        lines += ["", "**Questions for the reporter:**"]
        lines += [f"- {q['question'].strip()} ({q['settles'].strip()})" for q in questions]
    return "\n".join(lines)


def is_useful(report: dict[str, Any] | None, label: str | None) -> bool:
    """Bar 4: a non-reproduction names the code involved and, for a possible bug, what is missing.

    A feature request, a duplicate or a usage question only has to name the code: nothing is
    missing for it to be settled (luxon#649 asks how to print a quote and the answer is in the
    docs)."""
    if not report:
        return False
    names_code = any(CODE_LOCATION.fullmatch(loc.strip()) for loc in report.get("locations", []))
    if not names_code:
        return False
    if label in ("feature_request", "duplicate", "question", "already_covered"):
        return True
    says_missing = any(m in MISSING_TEXT for m in report.get("missing", []))
    return says_missing or bool(report.get("questions"))
