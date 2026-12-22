import json
import subprocess
import sys

import pytest

from issue_to_repro import report
from issue_to_repro.expected_failure import js_runner, mark, mark_js, mark_pytest
from issue_to_repro.tools.sandbox import check_expected_failure, run_reproduction

FAILING = "from demo import add\n\n\ndef test_add():\n    assert add(2, 2) == 4\n"


def test_pytest_tests_get_a_strict_xfail_on_each_test():
    code = (
        '"""Issue 8."""\nfrom __future__ import annotations\n\nfrom demo import add\n\n\n'
        '@pytest.mark.parametrize("a", [1])\ndef test_a(a):\n    assert add(a, 1) == 3\n\n\n'
        "class TestB:\n    def test_b(self):\n        assert add(1, 1) == 2\n\n    def helper(self):\n"
        "        pass\n\n\ndef helper():\n    pass\n"
    )
    marked = mark_pytest(code, "issue #8")
    assert marked.runner == "pytest" and marked.code is not None
    lines = marked.code.splitlines()
    assert lines[:3] == ['"""Issue 8."""', "from __future__ import annotations", "import pytest"]
    assert marked.code.count('@pytest.mark.xfail(strict=True, reason="issue #8")') == 2
    assert lines[lines.index("def test_a(a):") - 2].startswith("@pytest.mark.xfail")  # above all
    assert "    @pytest.mark.xfail" in marked.code  # the method keeps its indent
    compile(marked.code, "t.py", "exec")


@pytest.mark.parametrize(
    ("code", "why"),
    [
        (
            "import pytest\n\n@pytest.mark.skipif(True, reason='x')\ndef test_a():\n    pass\n",
            "skip",
        ),
        ("def helper():\n    pass\n", "no test"),
        ("def test_a(:\n", "parse"),
    ],
)
def test_pytest_tests_that_are_not_marked(code, why):
    marked = mark_pytest(code)
    assert marked.code is None and why in marked.note


def test_js_tests_use_the_runner_s_marker():
    code = (
        "import { describe, it, expect } from 'vitest'\n\ndescribe('x', () => {\n"
        "  it('a', () => {\n    expect(1).toBe(2)\n  })\n  test ('b', async () => {})\n})\n"
    )
    vitest = mark_js(code, "vitest", "issue #3")
    assert vitest.code is not None and vitest.code.startswith("// Expected to fail: issue #3.\n")
    assert "  it.fails('a'" in vitest.code and "  test.fails ('b'" in vitest.code
    assert "describe(" in vitest.code and "describe.fails" not in vitest.code
    jest = mark_js(code, "jest")
    assert jest.code is not None and "it.failing('a'" in jest.code


@pytest.mark.parametrize(
    ("code", "why"),
    [
        ("expectTypeOf(f()).toEqualTypeOf<number>()\n", "checks types"),
        ("test.each([1])('a %i', () => {})\n", "modified"),
        ("it.skip('a', () => {})\n", "modified"),
        ("const x = 1\n", "no it("),
    ],
)
def test_js_tests_that_are_not_marked(code, why):
    marked = mark_js(code, "vitest")
    assert marked.code is None and why in marked.note


def _project(root, runner, version):
    root.mkdir(parents=True, exist_ok=True)
    (root / "package.json").write_text(json.dumps({"devDependencies": {runner: version}}))
    installed = root / "node_modules" / runner
    installed.mkdir(parents=True)
    (installed / "package.json").write_text(json.dumps({"version": version}))


def test_the_runner_and_its_version_decide(tmp_path):
    code = "it('a', () => {})\n"
    _project(tmp_path / "old", "jest", "27.5.1")
    old = mark(tmp_path / "old", "issue-repro-1.test.js", code)
    assert old.code is None and "Jest 27.5 has no test.failing" in old.note
    _project(tmp_path / "new", "jest", "29.7.0")
    assert js_runner(tmp_path / "new", "issue-repro-1.test.js") == ("jest", (29, 7))
    assert "it.failing(" in (mark(tmp_path / "new", "issue-repro-1.test.js", code).code or "")
    _project(tmp_path / "vi", "vitest", "1.6.0")
    assert "it.fails(" in (mark(tmp_path / "vi", "issue-repro-1.test.ts", code).code or "")
    (tmp_path / "none").mkdir()
    (tmp_path / "none" / "package.json").write_text("{}")
    assert mark(tmp_path / "none", "issue-repro-1.test.js", code).code is None
    assert mark(None, "issue-repro-1.test.js", code).code is None
    assert mark(None, "test_issue_repro_1.py", FAILING).code is not None


def test_the_marked_test_passes_where_the_plain_one_fails(workspace):
    """The sandbox check behind the posted version, on a real pytest run."""
    assert run_reproduction(str(workspace), "test_issue_repro_8.py", FAILING)["verdict"] == (
        "reproduced"
    )
    marked = mark(workspace, "test_issue_repro_8.py", FAILING)
    assert marked.code is not None
    checked = check_expected_failure(str(workspace), "test_issue_repro_8.py", marked.code)
    assert checked["passes"] is True
    assert (workspace / "test_issue_repro_8.py").read_text() == FAILING  # put back
    # With the bug fixed, the strict xfail fails on purpose.
    source = workspace / "demo" / "__init__.py"
    source.write_text(source.read_text().replace("a - b", "a + b"))
    (workspace / "test_issue_repro_8.py").write_text(marked.code)
    run = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "test_issue_repro_8.py"],
        cwd=workspace,
        capture_output=True,
        text=True,
        check=False,
    )
    assert run.returncode == 1 and "XPASS(strict)" in run.stdout
    # A marked version that does not pass on the current code is not offered.
    assert not check_expected_failure(
        str(workspace), "test_issue_repro_8.py", "def test_x():\n    assert 0\n"
    )["passes"]
    with pytest.raises(ValueError):
        check_expected_failure(str(workspace), "test_issue_repro_99.py", "x")


def test_the_report_folds_the_marked_test_and_drops_it_when_too_long():
    args = {"verified": True, "label": "bug", "test_path": "t.test.ts", "test_code": "it('a')"}
    text = report.render({"headline": "h"}, **args, expected_failure="it.fails('a')",
                         expected_note="marked with test.fails")  # fmt: skip
    assert "<details><summary>Commit it now, marked as an expected failure" in text
    assert "```ts\n// t.test.ts\nit.fails('a')\n```\n\n</details>" in text
    assert "It is marked with test.fails." in text
    long = report.render({"headline": "h"}, **args, expected_failure="x" * 3_500)
    assert "<details>" not in long
    assert "<details>" not in report.render({"headline": "h"}, **args)
    unverified = {**args, "verified": False}
    assert "<details>" not in report.render({"headline": "h"}, **unverified, expected_failure="x")


def test_jest_tests_import_it_from_jest_globals_when_it_is_installed(tmp_path):
    """React Hook Form's jest-preview replaces the global it and test with wrappers that have no
    .failing, so the marked test imports Jest's own."""
    _project(tmp_path, "jest", "29.7.0")
    globals_ = tmp_path / "node_modules" / "@jest" / "globals"
    globals_.mkdir(parents=True)
    (globals_ / "package.json").write_text("{}")
    code = "describe('x', () => {\n  it('a', () => {})\n})\ntest('b', () => {})\n"
    marked = mark(tmp_path, "src/__tests__/issue-repro-1.test.ts", code)
    assert marked.code is not None
    assert "import { it, test } from '@jest/globals';\n" in marked.code
    already = "import { it } from '@jest/globals'\nit('a', () => {})\n"
    assert marked.code.count("@jest/globals") == 1
    again = mark(tmp_path, "src/__tests__/issue-repro-1.test.ts", already).code or ""
    assert again.count("@jest/globals") == 1
    assert "@jest/globals" not in (mark_js(code, "vitest", jest_globals=True).code or "")
