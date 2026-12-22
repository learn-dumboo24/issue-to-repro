import json

from issue_to_repro.backtest.report import load_results, render_markdown, summarize
from issue_to_repro.report import is_useful, outcome_for, render

REPORT = {
    "outcome": "not_reproduced",
    "headline": "The parser keeps a leading CR-LF.",
    "locations": ["tomlkit/parser.py:120-140"],
    "tried": "Parsed the reporter's document; the value starts with CR-LF.",
    "missing": ["version"],
    "questions": [{"question": "Which tomlkit version?", "settles": "rules out a fixed release"}],
}


def test_outcome_comes_from_the_facts():
    assert outcome_for(True, "bug") == "reproduced"
    assert outcome_for(False, "bug") == "not_reproduced"
    assert outcome_for(False, "question") == "not_a_bug"
    assert outcome_for(False, None) == "not_a_bug"


def test_render_a_non_reproduction():
    md = render(REPORT, verified=False, label="bug", test_path=None, test_code=None)
    assert md.startswith("**NOT REPRODUCED:** The parser keeps a leading CR-LF.")
    assert "`tomlkit/parser.py:120-140`" in md
    assert "**Missing to reproduce it:** the versions involved" in md
    assert "- Which tomlkit version? (rules out a fixed release)" in md


def test_render_a_verified_reproduction_shows_the_pipelines_test_not_questions():
    md = render(
        {**REPORT, "outcome": "not_a_bug"},
        verified=True,
        label="bug",
        test_path="test_issue_repro_9.py",
        test_code="def test_x():\n    assert 1 == 2\n",
    )
    assert md.startswith("**REPRODUCED:**")
    assert "# test_issue_repro_9.py\ndef test_x():" in md
    assert "Questions" not in md and "Missing" not in md


def test_render_names_the_label_of_a_non_bug():
    md = render(REPORT, verified=False, label="feature_request", test_path=None, test_code=None)
    assert md.startswith("**NOT A BUG REPORT (feature request):**")


def test_usefulness():
    assert is_useful(REPORT, "bug")
    assert not is_useful(None, "bug")
    assert not is_useful({**REPORT, "locations": ["somewhere in the parser"]}, "bug")
    nothing_missing = {**REPORT, "missing": ["none"], "questions": []}
    assert not is_useful(nothing_missing, "bug")
    assert is_useful(nothing_missing, "feature_request")
    assert is_useful(nothing_missing, "question")


def test_backtest_report_counts_useful_failures(tmp_path):
    base = {
        "issue_number": 1, "attempts": 0, "test_path": None, "test_code": None,
        "fix_runs": None, "llm_calls": None, "prompt_tokens": None, "output_tokens": None,
        "latency_s": None, "stopped": None, "final_report": "", "error": None, "models": "m",
    }  # fmt: skip
    rows = [
        {**base, "case_id": "o/r#1", "verdict": "reproduced", "fail_to_pass": True, "label": "bug"},
        {**base, "case_id": "o/r#2", "verdict": "no_attempt", "fail_to_pass": None,
         "label": "bug", "report": REPORT},
        {**base, "case_id": "o/r#3", "verdict": "no_attempt", "fail_to_pass": None,
         "label": "question", "report": None},
        {**base, "case_id": "o/r#4", "verdict": "reproduced", "fail_to_pass": False,
         "label": "bug", "report": None},
    ]  # fmt: skip
    path = tmp_path / "r.jsonl"
    path.write_text("".join(json.dumps(r) + "\n" for r in rows))
    results = load_results(path)
    summary = summarize(results)
    assert (summary.useful_failures, summary.not_verified, summary.measured) == (1, 2, False)
    md = render_markdown(results, "T")
    assert "| 1 of 2 |" in md and "| Tokens and latency | not recorded |" in md
    assert "| o/r#3 | question | no_attempt | – | 0 | – | – | – |  |" in md
