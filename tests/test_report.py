import json

import pytest

from issue_to_repro.backtest.report import load_results, render_markdown, summarize


def result(case: str, verdict: str, f2p, tokens: int, latency: float, **extra) -> dict:
    return {
        "case_id": case,
        "verdict": verdict,
        "fail_to_pass": f2p,
        "attempts": 1,
        "llm_calls": 5,
        "prompt_tokens": tokens,
        "output_tokens": 0,
        "latency_s": latency,
        "stopped": None,
        **extra,
    }


RESULTS = [
    result("o/r#1", "reproduced", True, 1000, 10, models="m1/m2"),
    result("o/r#2", "reproduced", False, 3000, 30),
    result("o/r#3", "no_attempt", None, 500, 5, stopped="llm_call_limit"),
    result("o/r#4", "setup_error", None, 0, 1, error="boom"),
]


def test_summarize():
    s = summarize(RESULTS)
    assert (s.cases, s.verified, s.reproduced) == (4, 1, 2)
    assert s.verified_rate == 0.25 and s.precision == 0.5
    assert s.verdicts == {"reproduced": 2, "no_attempt": 1, "setup_error": 1}
    assert (s.total_tokens, s.tokens_per_case) == (4500, 1125)
    assert (s.latency_p50_s, s.latency_p95_s) == (10, 30)


def test_near_copies_are_counted_and_marked():
    rows = [
        result("o/r#1", "reproduced", True, 10, 1, near_copy=True),
        result("o/r#2", "reproduced", True, 10, 1, near_copy=False),
        result("o/r#3", "reproduced", False, 10, 1, near_copy=True),  # not confirmed
    ]
    assert summarize(rows).near_copies == 1
    markdown = render_markdown(rows, "T")
    assert "nearly copy the maintainers' own test (may be recalled) | 1 |" in markdown
    assert markdown.count("(near-copy)") == 1
    assert "nearly copy" not in render_markdown(RESULTS, "T")


def test_empty_summary():
    s = summarize([])
    assert (s.cases, s.verified_rate, s.precision, s.latency_p95_s) == (0, 0.0, 0.0, 0.0)


def test_markdown(tmp_path):
    path = tmp_path / "r.jsonl"
    path.write_text("".join(json.dumps(r) + "\n" for r in RESULTS))
    md = render_markdown(load_results(path), "Click")
    assert md.startswith("# Click")
    assert "**Verified reproductions: 1/4 (25%)**" in md
    assert "| o/r#1 |  | reproduced | ✅ |" in md and "| o/r#2 |  | reproduced | ❌ |" in md
    assert "llm_call_limit" in md and "boom" in md
    assert "| Models (coordinator/worker) | m1/m2 |" in md


def test_load_results_keeps_latest_row_per_case(tmp_path):
    path = tmp_path / "r.jsonl"
    retry = result("o/r#3", "reproduced", True, 10, 1)
    path.write_text("".join(json.dumps(r) + "\n" for r in [*RESULTS, retry]))
    loaded = load_results(path)
    assert len(loaded) == 4
    assert next(r for r in loaded if r["case_id"] == "o/r#3")["verdict"] == "reproduced"


def test_wilson_interval_shows_how_little_a_small_sample_proves():
    from issue_to_repro.backtest.report import interval_text, wilson_interval

    low, high = wilson_interval(9, 9)
    assert (round(low, 2), high) == (0.70, 1.0)
    low, high = wilson_interval(5, 10)
    assert (round(low, 2), round(high, 2)) == (0.24, 0.76)
    assert wilson_interval(0, 0) == (0.0, 1.0)
    assert interval_text((0.7012, 1.0)) == "95% CI 70%–100%"
    with pytest.raises(ValueError):
        wilson_interval(3, 2)


def test_an_either_or_test_tells_the_maintainer_what_to_tighten():
    from issue_to_repro import report as r

    base = {"headline": "h", "locations": ["a.py:1"]}
    text = r.render(base, verified=True, label="bug", test_path="test_issue_repro_1.py",
                    test_code="def test(): pass", tighten="Once you pick throwing, assert the error.")  # fmt: skip
    assert "**Once you choose a fix:** Once you pick throwing, assert the error." in text
    plain = r.render(base, verified=True, label="bug", test_path="test_issue_repro_1.py",
                     test_code="def test(): pass")  # fmt: skip
    assert "Once you choose" not in plain
