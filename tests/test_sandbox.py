import pytest

from issue_to_repro.tools import run_reproduction_tool
from issue_to_repro.tools.sandbox import (
    RunOutcome,
    Verdict,
    addopts_without,
    addopts_without_coverage,
    classify_run,
    combine,
    project_addopts,
    run_reproduction,
    try_fix,
    unrecognized_arguments,
)

FAILING = "from demo import add\n\ndef test_add():\n    assert add(2, 2) == 4\n"
PASSING = "from demo import add\n\ndef test_add_zero():\n    assert add(1, 0) == 1\n"
BROKEN_IMPORT = "from demo import multiply\n\ndef test_x():\n    assert multiply(2, 2) == 4\n"
MISSING_FIXTURE = "def test_x(no_such_fixture):\n    assert True\n"


@pytest.mark.parametrize(
    ("code", "verdict"),
    [
        (FAILING, "reproduced"),
        (PASSING, "not_reproduced"),
        (BROKEN_IMPORT, "invalid"),
        (MISSING_FIXTURE, "invalid"),
    ],
)
def test_run_reproduction_verdicts(workspace, code, verdict):
    result = run_reproduction(str(workspace), "tests/test_issue_repro_1.py", code)
    assert result["verdict"] == verdict, result["last_output_tail"]


MIXED = (
    "from demo import add\n\n"
    "def test_bug():\n    assert add(2, 2) == 4\n\n"
    "def test_current_behaviour():\n    assert add(2, 2) == 0\n"
)


def test_a_file_where_some_tests_pass_is_not_a_reproduction(workspace):
    result = run_reproduction(str(workspace), "test_issue_repro_3.py", MIXED)
    assert (result["verdict"], result["runs"]) == ("invalid", ["partial"])
    assert "Every test must fail" in result["note"]
    assert "note" not in run_reproduction(str(workspace), "test_issue_repro_4.py", FAILING)


def test_invalid_run_stops_early(workspace):
    result = run_reproduction(str(workspace), "test_issue_repro_2.py", BROKEN_IMPORT)
    assert result["runs"] == ["invalid"]


@pytest.mark.parametrize(
    "bad", ["../escape/test_issue_repro_1.py", "tests/test_other.py", "conftest.py"]
)
def test_rejects_paths_outside_naming_rule(workspace, bad):
    with pytest.raises(ValueError):
        run_reproduction(str(workspace), bad, FAILING)


def test_rejects_checkout_outside_workspace(workspace, tmp_path_factory):
    outside = tmp_path_factory.mktemp("outside")
    with pytest.raises(ValueError, match="outside the workspace"):
        run_reproduction(str(outside), "test_issue_repro_1.py", FAILING)


def test_tool_wrapper_reports_errors_instead_of_raising(workspace):
    result = run_reproduction_tool(str(workspace), "../x/test_issue_repro_1.py", FAILING)
    assert result["status"] == "error"
    assert "ValueError" in result["error"]


def test_classify_run_exit_codes():
    assert classify_run(0, "") is RunOutcome.PASSED
    assert classify_run(1, "1 failed") is RunOutcome.FAILED
    assert classify_run(1, "2 failed in 0.10s") is RunOutcome.FAILED
    assert classify_run(1, "1 failed, 1 passed in 0.11s") is RunOutcome.PARTIAL
    assert classify_run(1, "1 failed, 2 passed, 1 warning in 2.5s") is RunOutcome.PARTIAL
    assert classify_run(1, "1 failed, 1 xpassed in 0.11s") is RunOutcome.PARTIAL
    assert classify_run(1, "passed\n1 failed in 0.1s") is RunOutcome.FAILED  # not one summary
    assert classify_run(1, "E   ModuleNotFoundError: No module named 'x'") is RunOutcome.INVALID
    # pytest crashed before running anything: exit 1, but no test was reported as failing.
    crash = (
        "Traceback (most recent call last):\nModuleNotFoundError: No module named 'pkg_resources'"
    )
    assert classify_run(1, crash) is RunOutcome.ERROR
    assert classify_run(1, "FAILED test_x.py::test_a - assert False") is RunOutcome.FAILED  # -qq
    assert classify_run(2, "error during collection") is RunOutcome.INVALID
    assert classify_run(5, "no tests ran") is RunOutcome.INVALID
    assert classify_run(3, "INTERNALERROR") is RunOutcome.ERROR


def test_combine():
    F, P = RunOutcome.FAILED, RunOutcome.PASSED
    assert combine([F, F, F]) is Verdict.REPRODUCED
    assert combine([P, P]) is Verdict.NOT_REPRODUCED
    assert combine([F, P]) is Verdict.FLAKY
    assert combine([F, RunOutcome.TIMEOUT]) is Verdict.ERROR
    with pytest.raises(ValueError):
        combine([])


def test_timeout_is_an_error_not_a_reproduction(workspace, monkeypatch):
    monkeypatch.setenv("TEST_TIMEOUT_S", "1")
    slow = "import time\n\ndef test_slow():\n    time.sleep(10)\n"
    result = run_reproduction(str(workspace), "test_issue_repro_3.py", slow)
    assert result["verdict"] == "error"
    assert result["runs"] == ["timeout"]
    assert "timed out after 1s" in result["last_output_tail"]


def test_addopts_naming_a_missing_plugin_are_dropped_for_a_rerun(workspace):
    (workspace / "pyproject.toml").write_text(
        "[tool.pytest.ini_options]\naddopts = \"--no-such-plugin-flag -m 'not slow'\"\n"
    )
    result = run_reproduction(str(workspace), "test_issue_repro_5.py", FAILING)
    assert result["verdict"] == "reproduced", result["last_output_tail"]
    assert "the rest need a plugin that is not installed" in result["last_output_tail"]


def test_project_addopts_and_what_is_left_of_them(tmp_path):
    assert project_addopts(tmp_path) is None
    assert addopts_without(tmp_path, ["--cov"]) is None
    (tmp_path / "setup.cfg").write_text("[tool:pytest]\naddopts = --cov\n  -ra\n")
    assert project_addopts(tmp_path) == "--cov -ra"
    (tmp_path / "tox.ini").write_text("[pytest]\naddopts = --strict-markers\n")
    assert project_addopts(tmp_path) == "--strict-markers"
    (tmp_path / "pyproject.toml").write_text(
        '[tool.pytest.ini_options]\naddopts = ["--cov", "--cov-report=term", "-ra"]\n'
    )
    assert project_addopts(tmp_path) == "--cov --cov-report=term -ra"
    assert addopts_without(tmp_path, ["--cov", "--cov-report=term"]) == "-ra"
    assert addopts_without(tmp_path, ["--other"]) is None  # not from addopts: no rerun
    (tmp_path / "pytest.ini").write_text("[pytest]\naddopts = --cov 'unclosed\n")
    assert project_addopts(tmp_path) == "--cov 'unclosed"
    assert addopts_without(tmp_path, ["--cov"]) is None
    (tmp_path / "pytest.ini").write_text("[pytest]\nminversion = 6\n")
    assert project_addopts(tmp_path) is None
    (tmp_path / "pytest.ini").write_text("not an ini file")
    assert project_addopts(tmp_path) is None
    assert unrecognized_arguments(
        "x\nerror: unrecognized arguments: --cov --cov-report=term\n"
    ) == [
        "--cov",
        "--cov-report=term",
    ]
    assert unrecognized_arguments("all good") == []


def test_coverage_is_off_in_a_reproduction(workspace):
    # pytest-cov would write .coverage into the checkout, which the Docker sandbox mounts read-only.
    (workspace / "pyproject.toml").write_text(
        '[tool.pytest.ini_options]\naddopts = "--cov demo --cov-report=term -q"\n'
    )
    result = run_reproduction(str(workspace), "test_issue_repro_6.py", FAILING)
    assert result["verdict"] == "reproduced", result["last_output_tail"]
    assert not (workspace / ".coverage").exists()


def test_addopts_without_coverage(tmp_path):
    assert addopts_without_coverage(tmp_path) is None
    (tmp_path / "pytest.ini").write_text("[pytest]\naddopts = -ra --strict-markers\n")
    assert addopts_without_coverage(tmp_path) is None
    (tmp_path / "pytest.ini").write_text(
        "[pytest]\naddopts = --cov src --cov-report term-missing --cov-report=xml --cov-branch"
        " --no-cov-on-fail --cov -ra\n"
    )
    assert addopts_without_coverage(tmp_path) == "-ra"
    (tmp_path / "pytest.ini").write_text("[pytest]\naddopts = --cov 'unclosed\n")
    assert addopts_without_coverage(tmp_path) is None


def test_try_fix_runs_the_test_with_a_fix_and_undoes_it(workspace):
    from issue_to_repro.tools import call_tool

    source = workspace / "demo" / "__init__.py"
    before = source.read_text()
    assert run_reproduction(str(workspace), "test_issue_repro_8.py", FAILING)["verdict"] == (
        "reproduced"
    )
    right = [{"path": "demo/__init__.py", "old": "return a - b", "new": "return a + b"}]
    result = try_fix(str(workspace), "test_issue_repro_8.py", right)
    assert result["passes_with_fix"] is True and result["verdict_with_fix"] == "not_reproduced"
    assert source.read_text() == before  # undone
    wrong = [{"path": "demo/__init__.py", "old": "return a - b", "new": "return a - b  # no-op"}]
    assert try_fix(str(workspace), "test_issue_repro_8.py", wrong)["passes_with_fix"] is False
    assert source.read_text() == before
    for bad, error in [
        ([], "between 1 and"),
        ([{"path": "demo/__init__.py", "old": "nowhere", "new": "x"}], "exactly once"),
        ([{"path": "../outside.py", "old": "a", "new": "b"}], "not a source file"),
        ([{"path": "test_issue_repro_8.py", "old": "add", "new": "x"}], "not a source file"),
        ([{"path": "demo/__init__.py", "old": "return a - b", "new": "x" * 5_000}], "small"),
    ]:
        with pytest.raises(ValueError, match=error):
            try_fix(str(workspace), "test_issue_repro_8.py", bad)
    with pytest.raises(ValueError, match="not an existing"):
        try_fix(str(workspace), "test_issue_repro_99.py", right)
    (workspace / "node_modules" / "x").mkdir(parents=True)
    (workspace / "node_modules" / "x" / "i.py").write_text("v = 1\n")
    vendored = [{"path": "node_modules/x/i.py", "old": "v = 1", "new": "v = 2"}]
    with pytest.raises(ValueError, match="not a source file"):
        try_fix(str(workspace), "test_issue_repro_8.py", vendored)
    # A failed edit midway undoes the ones before it.
    two = [*right, {"path": "demo/__init__.py", "old": "nowhere", "new": "x"}]
    with pytest.raises(ValueError):
        try_fix(str(workspace), "test_issue_repro_8.py", two)
    assert source.read_text() == before
    wrapped = call_tool(
        "try_fix",
        {"repo_dir": str(workspace), "test_relpath": "test_issue_repro_8.py", "edits": right},
    )
    assert wrapped["status"] == "ok" and wrapped["result"]["passes_with_fix"] is True


def test_a_test_also_runs_on_the_older_framework_the_ci_covers(workspace, monkeypatch):
    """jotai#1668: the test passed with the fix on React 18 but failed on React 17, which jotai's
    CI also runs. jotai#1235: the bug shows only on React 18, so on 17 the test passes before the
    fix, which is fine."""
    from issue_to_repro.tools import node, sandbox

    older = node.OlderVersion("react", 17, workspace / ".issue-repro-older", ("react",))
    monkeypatch.setattr(sandbox.node, "older_version", lambda root: older)
    on_older: list[RunOutcome] = []

    def run_node(root, target, timeout_s, zone=None, older=None):
        assert older is not None  # only the older runs come here; the rest run with pytest
        return on_older[0], "1 failed, 0 passed, 1 total"

    monkeypatch.setattr(sandbox, "_run_node_once", run_node)
    on_older[:] = [RunOutcome.PASSED]
    result = run_reproduction(str(workspace), "test_issue_repro_8.py", FAILING)
    assert result["older"]["version"] == "React 17" and set(result["older"]["runs"]) == {"passed"}
    assert "bug shows only on the newer version" in result["note"]
    on_older[:] = [RunOutcome.FAILED]
    result = run_reproduction(str(workspace), "test_issue_repro_8.py", FAILING)
    assert "try_fix runs the test with a fix on both versions" in result["note"]
    on_older[:] = [RunOutcome.INVALID]
    result = run_reproduction(str(workspace), "test_issue_repro_8.py", FAILING)
    assert result["older"]["runs"] == ["invalid"] and "could not run on React 17" in result["note"]

    right = [{"path": "demo/__init__.py", "old": "return a - b", "new": "return a + b"}]
    on_older[:] = [RunOutcome.FAILED]
    answer = try_fix(str(workspace), "test_issue_repro_8.py", right)
    assert answer["passes_with_fix"] is False and "fails on React 17" in answer["note"]
    on_older[:] = [RunOutcome.PASSED]
    answer = try_fix(str(workspace), "test_issue_repro_8.py", right)
    assert answer["passes_with_fix"] is True and set(answer["older"]["runs"]) == {"passed"}
    assert set(sandbox.rerun_on_older(str(workspace), "test_issue_repro_8.py") or []) == {"passed"}
    monkeypatch.setattr(sandbox.node, "older_version", lambda root: None)
    assert sandbox.rerun_on_older(str(workspace), "test_issue_repro_8.py") is None


def test_a_test_that_accepts_two_outcomes_gets_a_note(tmp_path):
    """zod#2734 accepted symbol keys kept or refused; jotai#1347 an error thrown or logged."""
    from issue_to_repro.tools.sandbox import _either_or_note

    test = tmp_path / "issue-repro-1.test.ts"
    for code in (
        'expect(["bar", "symbol key refused"]).toContain(parse())',
        "jest.spyOn(console, 'error'); try { run() } catch (e) { seen.push(e) }",
        "expect(result === null || result instanceof TypeError).toBe(true)",
    ):
        test.write_text(code)
        assert "`tighten`" in (_either_or_note(test) or "")
    for code in ("expect(parse()).toEqual({ foo: 'foo' })", "jest.spyOn(console, 'error')"):
        test.write_text(code)
        assert _either_or_note(test) is None
    assert _either_or_note(tmp_path / "missing.test.ts") is None


def test_two_try_fix_calls_at_once_are_refused(workspace):
    """Run 12: two try_fix calls on one checkout mixed their edits and both answers were wrong."""
    import os
    import subprocess

    from issue_to_repro.tools.sandbox import FIX_LOCK, fix_in_progress, fix_lock

    run_reproduction(str(workspace), "test_issue_repro_8.py", FAILING)
    right = [{"path": "demo/__init__.py", "old": "return a - b", "new": "return a + b"}]
    with fix_lock(workspace):
        assert fix_in_progress(workspace)
        with pytest.raises(ValueError, match="Another try_fix"):
            try_fix(str(workspace), "test_issue_repro_8.py", right)
        with pytest.raises(ValueError, match="try_fix"):
            run_reproduction(str(workspace), "test_issue_repro_8.py", FAILING)
    assert not fix_in_progress(workspace) and not (workspace / FIX_LOCK).exists()
    # A lock left by a process that died is taken over.
    gone = subprocess.Popen(["true"])
    gone.wait()
    (workspace / FIX_LOCK).write_text(str(gone.pid))
    assert not fix_in_progress(workspace)
    assert try_fix(str(workspace), "test_issue_repro_8.py", right)["passes_with_fix"] is True
    (workspace / FIX_LOCK).write_text(str(os.getpid()))  # a live holder
    with pytest.raises(ValueError, match="Another try_fix"):
        try_fix(str(workspace), "test_issue_repro_8.py", right)
    (workspace / FIX_LOCK).unlink()
