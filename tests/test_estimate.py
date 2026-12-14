import json

import pytest

from issue_to_repro.backtest.estimate import Assumptions, estimate_case, percentile, summarize
from issue_to_repro.cli import main
from issue_to_repro.config import Settings

FAILING = "from demo import add\n\ndef test_add():\n    assert add(2, 2) == 4\n"


def case_dir(tmp_path, workspace, label="bug", attempts=1, reviews=1):
    d = tmp_path / "case"
    d.mkdir(parents=True)
    (d / "case.json").write_text(json.dumps({"case_id": "o/r#1", "checkout": str(workspace)}))
    (d / "task.md").write_text("Reproduce GitHub issue o/r#1. add(2, 2) gives 0.")
    log = [{"tool": "read_file", "args": {"path": "demo/__init__.py"}, "status": "ok"}]
    repro = []
    for _ in range(attempts):
        log.append({"tool": "run_reproduction", "args": {"test_relpath": "t.py"}, "status": "ok"})
        result = {"verdict": "reproduced", "runs": ["failed"] * 3, "test_path": "t.py"}
        repro.append({"status": "ok", "result": {**result, "test_code": FAILING}})
    (d / "tools.jsonl").write_text("".join(json.dumps(r) + "\n" for r in log))
    (d / "repro.jsonl").write_text("".join(json.dumps(r) + "\n" for r in repro))
    triage = {"label": label, "evidence": "e", "summary": "s", "locations": ["demo/__init__.py:2"]}
    (d / "triage.json").write_text(json.dumps(triage))
    for n in range(1, reviews + 1):
        (d / f"review-{n}.json").write_text(json.dumps({"accept": True, "reason": "r", "fix": ""}))
    return d


def test_a_bug_runs_every_agent(tmp_path, workspace):
    row = estimate_case(case_dir(tmp_path, workspace), Settings(), Assumptions())
    assert set(row["per_agent"]) == {"triager", "reproducer", "reviewer", "reporter"}
    reproducer = row["per_agent"]["reproducer"]
    # The triager's read is handed over, so the reproducer only runs the test: one call.
    assert reproducer["calls"] == 1 and row["per_agent"]["triager"]["calls"] == 2
    assert reproducer["input_tokens"] > row["per_agent"]["triager"]["input_tokens"] / 2
    assert row["total"]["cost_usd"] == pytest.approx(
        sum(a["cost_usd"] for a in row["per_agent"].values())
    )


def test_reads_past_the_triager_budget_are_the_reproducers(tmp_path, workspace):
    d = case_dir(tmp_path, workspace)
    log = [json.loads(line) for line in (d / "tools.jsonl").read_text().splitlines()]
    read = log[0]
    (d / "tools.jsonl").write_text("".join(json.dumps(r) + "\n" for r in [read] * 3 + log[1:]))
    row = estimate_case(d, Settings(triager_max_tool_calls=2), Assumptions())
    assert row["per_agent"]["triager"]["calls"] == 3  # two reads and its report
    assert row["per_agent"]["reproducer"]["calls"] == 2  # the third read and the test


def test_a_feature_request_stops_after_triage(tmp_path, workspace):
    row = estimate_case(
        case_dir(tmp_path, workspace, label="feature_request"), Settings(), Assumptions()
    )
    assert set(row["per_agent"]) == {"triager", "reporter"}


def test_more_attempts_and_thinking_cost_more(tmp_path, workspace):
    one = estimate_case(case_dir(tmp_path / "a", workspace), Settings(), Assumptions())
    three = estimate_case(
        case_dir(tmp_path / "b", workspace, attempts=3, reviews=3), Settings(), Assumptions()
    )
    assert three["total"]["cost_usd"] > one["total"]["cost_usd"]
    lean = Assumptions(thinking_tokens={"low": 0, "medium": 0, "high": 0})
    cheap = estimate_case(case_dir(tmp_path / "c", workspace), Settings(), lean)
    assert cheap["total"]["cost_usd"] < one["total"]["cost_usd"]


def test_summary_and_cli(tmp_path, workspace, capsys):
    d = case_dir(tmp_path, workspace)
    out = tmp_path / "est.jsonl"
    main(["backtest", "estimate", "--case-dir", str(d), "--out", str(out)])
    summary = json.loads(capsys.readouterr().out)
    assert summary["cases"] == 1 and summary["cost_median"] > 0
    assert json.loads(out.read_text())["case_id"] == "o/r#1"
    assert percentile([], 50) == 0.0 and percentile([1, 3], 50) == 2
    assert summarize([])["cost_max"] == 0.0
