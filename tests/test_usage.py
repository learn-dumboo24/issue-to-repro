import json

from issue_to_repro.backtest.usage import usage_markdown


def row(case, verdict, ftp, cost, seconds, label="bug", accepted=True, usage=None):
    return {"case_id": case, "verdict": verdict, "fail_to_pass": ftp, "cost_usd": cost,
            "latency_s": seconds, "label": label, "accepted": accepted, "usage": usage}  # fmt: skip


def agent(calls, out, seconds, cost):
    return {"calls": calls, "input_tokens": 1, "cache_write_tokens": 0, "cache_read_tokens": 0,
            "output_tokens": out, "seconds": seconds, "cost_usd": cost}  # fmt: skip


def test_usage_per_issue_and_per_agent(tmp_path, capsys, monkeypatch):
    rows = [
        row("o/r#1", "reproduced", True, 0.40, 125, usage={"triager": agent(3, 900, 20, 0.02),
                                                         "reproducer": agent(4, 9000, 90, 0.35)}),
        row("o/r#2", "reproduced", False, 0.60, 300, usage={"triager": agent(5, 1100, 30, 0.04),
                                                          "reproducer": agent(6, 12000, 200, 0.5)}),
        row("o/r#3", "no_attempt", None, 0.05, 30, label="feature_request",
            usage={"triager": agent(2, 500, 10, 0.01)}),
        row("o/r#4", "setup_error", None, None, 0),
    ]  # fmt: skip
    text = usage_markdown(rows)
    assert "| o/r#1 | bug | reproduced | yes | $0.40 | 2 min 05 s |" in text
    assert "| o/r#4 | bug | setup_error |  |  | 0 min 00 s |" in text
    assert "$1.05 in all; per issue at the median $0.40 and 2 min 05 s" in text
    assert "1 of 2 claimed tests confirmed by the real fix" in text
    assert "| triager | 3 | 3 | 900 | 20 s | $0.020 | $0.07 |" in text
    assert "| reproducer | 2 | 5 | 10,500 | 145 s | $0.425 | $0.85 |" in text
    assert "reviewer" not in text.split("| Agent |")[1]
    assert "in all" not in usage_markdown([row("o/r#5", "setup_error", None, None, 0)])

    from issue_to_repro.cli import main

    results = tmp_path / "r.jsonl"
    results.write_text("\n".join(json.dumps(r) for r in rows) + "\n")
    monkeypatch.setattr("sys.argv", ["issue-to-repro", "backtest", "usage", "--results",
                                     str(results), str(tmp_path / "missing.jsonl")])  # fmt: skip
    main()
    assert "$1.05 in all" in capsys.readouterr().out
