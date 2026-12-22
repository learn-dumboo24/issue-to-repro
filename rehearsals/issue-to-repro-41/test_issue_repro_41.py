import json

from issue_to_repro.backtest import agent_eval
from issue_to_repro.backtest.dataset import Case


def test_a_case_whose_checkout_is_gone_is_not_ready(tmp_path):
    case = Case(
        repo="o/r", issue_number=1, issue_title="t", issue_body="b", issue_labels=(),
        issue_url="https://github.com/o/r/issues/1", issue_created_at="2026-01-01T00:00:00Z",
        fix_commit="b" * 40, base_commit="a" * 40, committed_at="2026-01-02T00:00:00Z",
        fix_subject="fix", source_files=("x.py",), test_files=(),
    )  # fmt: skip
    eval_dir = tmp_path / "eval"
    case_dir = eval_dir / agent_eval.case_slug(case)
    case_dir.mkdir(parents=True)
    gone = str(tmp_path / "deleted-checkout")
    stored = {"case_id": case.case_id, "case_dir": str(case_dir), "checkout": gone}
    (case_dir / "case.json").write_text(json.dumps(stored))
    rows = agent_eval.prepare([case], tmp_path / "no-source", eval_dir, tmp_path / "ws")
    assert rows[0].get("checkout") != gone
