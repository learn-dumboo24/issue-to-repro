# test_issue_repro_41.py
import json
from pathlib import Path

from issue_to_repro.backtest import agent_eval
from issue_to_repro.backtest.dataset import Case

case = Case(
    repo="o/r",
    issue_number=1,
    issue_title="t",
    issue_body="b",
    issue_labels=(),
    issue_url="https://github.com/o/r/issues/1",
    issue_created_at="2026-01-01T00:00:00Z",
    fix_commit="b" * 40,
    base_commit="a" * 40,
    committed_at="2026-01-02T00:00:00Z",
    fix_subject="fix",
    source_files=("x.py",),
    test_files=(),
)


def test_prepare_does_not_report_case_with_deleted_checkout_as_ready(tmp_path):
    eval_dir = tmp_path / "eval"
    case_dir = eval_dir / agent_eval.case_slug(case)
    case_dir.mkdir(parents=True)
    stored = {
        "case_id": case.case_id,
        "case_dir": str(case_dir),
        "checkout": str(tmp_path / "deleted-checkout"),
    }
    (case_dir / "case.json").write_text(json.dumps(stored), encoding="utf-8")

    [row] = agent_eval.prepare([case], tmp_path / "no-source", eval_dir, tmp_path / "workspace")

    assert row["case_id"] == case.case_id
    assert "setup_error" in row or Path(row["checkout"]).is_dir()
