import json

import httpx2
import pytest

from issue_to_repro import rehearsal
from issue_to_repro.config import Settings
from issue_to_repro.team import final_result

GOOD_TEST = "from demo import add\n\n\ndef test_add():\n    assert add(2, 3) == 5\n"
REPORT = {"outcome": "reproduced", "headline": "add subtracts.", "locations": ["demo/__init__.py:1"],
          "tried": "", "missing": [], "questions": []}  # fmt: skip
TRIAGE = {"label": "bug", "evidence": "e", "summary": "add subtracts",
          "locations": ["demo/__init__.py:1"], "missing": ""}  # fmt: skip


def script_file(tmp_path, code=GOOD_TEST):
    (tmp_path / "test_issue_repro_7.py").write_text(code)
    script = {"triage": TRIAGE, "test_path": "test_issue_repro_7.py",
              "test_file": "test_issue_repro_7.py", "report": REPORT}  # fmt: skip
    path = tmp_path / "script.json"
    path.write_text(json.dumps(script))
    return path


def test_a_rehearsal_runs_the_real_team_against_canned_replies(workspace, tmp_path):
    script = rehearsal.load_script(script_file(tmp_path))
    run = rehearsal.run_prompt(script, workspace)(f"Issue o/demo#7 at {workspace}.", Settings())
    result = final_result(run)
    assert result["verified"] and run.accepted is True
    assert run.final_text.startswith("**REPRODUCED:**") and run.llm_calls == 5
    assert run.cost_usd and run.cost_usd > 0


def test_a_rehearsal_whose_test_passes_is_not_verified(workspace, tmp_path):
    passing = "from demo import add\n\n\ndef test_add():\n    assert add(3, 0) == 3\n"
    script = rehearsal.load_script(script_file(tmp_path, passing))
    run = rehearsal.run_prompt(script, workspace)(f"Issue o/demo#7 at {workspace}.", Settings())
    assert not final_result(run)["verified"]


@pytest.mark.parametrize(
    ("body", "error"),
    [({"system": rehearsal.agents.TRIAGER_SYSTEM, "model": "m"}, "stream"),
     ({"system": "other", "model": "m", "stream": True}, "unknown system")],
)  # fmt: skip
def test_the_canned_api_refuses_what_the_team_must_not_send(body, error):
    client = httpx2.Client(transport=rehearsal.transport({"triager": [{"text": "x"}]}))
    response = client.post("http://rehearsal.invalid/v1/messages", json=body)
    assert response.status_code == 400 and error in response.json()["error"]


@pytest.mark.parametrize("name", ["issue-to-repro-41", "luxon-728", "zod-6200"])
def test_the_shipped_rehearsals_load(name):
    from pathlib import Path

    root = Path(__file__).resolve().parents[1] / "rehearsals" / name
    script = rehearsal.load_script(root / "script.json")
    assert script["test_code"] and script["triage"]["label"] == "bug"
    event = json.loads((root / "event.json").read_text())
    from issue_to_repro.action import request_from_event

    request = request_from_event(event)
    assert request is not None and request.command == "run"
