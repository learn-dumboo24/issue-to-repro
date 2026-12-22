import os
import subprocess
import sys
from pathlib import Path

import pytest
from conftest import git

from issue_to_repro.backtest.checkout import (
    checkout_dir,
    checkout_python,
    install_env,
    install_plans,
    prepare_checkout,
    run_checked,
)
from issue_to_repro.backtest.dataset import Case
from issue_to_repro.tools.sandbox import run_reproduction


def make_case(base: str, fix: str) -> Case:
    return Case(
        repo="o/proj",
        issue_number=12,
        issue_title="t",
        issue_body="b",
        issue_labels=(),
        issue_url="u",
        issue_created_at="",
        fix_commit=fix,
        base_commit=base,
        committed_at="",
        fix_subject="Fix rounding",
        source_files=("pkg/core.py",),
        test_files=("tests/test_core.py",),
    )


def test_prepare_checkout_creates_worktree_at_base_and_installs_env(history, tmp_path):
    repo, base, fix = history
    commands: list[list[str]] = []

    def fake_uv(command: list[str]) -> None:
        commands.append(command)
        if command[0] == "git":
            run_checked(command)  # real worktree; only the uv installs are faked

    target = prepare_checkout(repo, make_case(base, fix), tmp_path / "ws", run=fake_uv)
    assert target == (tmp_path / "ws" / "proj-12").resolve()
    assert git(target, "rev-parse", "HEAD") == base
    assert (target / "pkg" / "core.py").read_text() == "x = 1\n"
    uv_venv, uv_install = commands[-2:]
    assert uv_venv[:2] == ["uv", "venv"]
    assert "pytest" in uv_install and "-e" in uv_install

    # Preparing again replaces the old worktree instead of failing.
    (target / "scratch.txt").write_text("leftover")
    prepare_checkout(repo, make_case(base, fix), tmp_path / "ws", run=fake_uv)
    assert not (target / "scratch.txt").exists()


def test_install_plans(tmp_path):
    assert install_plans(tmp_path) == [([], ["pytest"])]
    (tmp_path / "requirements").mkdir()
    (tmp_path / "requirements" / "tests.txt").write_text("hypothesis==3.0 \\\n  --hash=x\n# c\n")
    pinned = str(tmp_path / "requirements/tests.txt")
    assert install_plans(tmp_path) == [
        ([], ["-r", pinned, "pytest"]),
        ([], ["hypothesis", "pytest"]),
        ([], ["pytest"]),
    ]
    (tmp_path / "requirements" / "tests.in").write_text("hypothesis\n")
    assert install_plans(tmp_path)[0] == (
        [],
        ["-r", str(tmp_path / "requirements/tests.in"), "pytest"],
    )
    (tmp_path / "pyproject.toml").write_text(
        '[dependency-groups]\ntests = ["pytest>=8", "freezegun", {include-group = "x"}]\n'
        'x = ["coverage", {include-group = "tests"}]\n'
    )
    assert install_plans(tmp_path)[0] == ([], ["coverage", "freezegun", "pytest>=8", "pytest"])


def test_a_dev_group_is_used_when_there_is_no_test_group(tmp_path):
    (tmp_path / "pyproject.toml").write_text('[dependency-groups]\ndev = ["pytest-cov", "ruff"]\n')
    assert install_plans(tmp_path)[0] == ([], ["pytest-cov", "ruff", "pytest"])
    (tmp_path / "pyproject.toml").write_text(
        '[dependency-groups]\ndev = ["ruff"]\ntest = ["pytest-cov"]\n'
    )
    assert install_plans(tmp_path)[0] == ([], ["pytest-cov", "pytest"])


def test_install_plans_find_extras_and_poetry(tmp_path):
    (tmp_path / "pyproject.toml").write_text(
        '[project.optional-dependencies]\ntests = ["hypothesis"]\ndocs = ["sphinx"]\n'
        "[tool.poetry.dev-dependencies]\npython = '^3.8'\npytest-mock = '^3'\n"
        "[tool.poetry.group.docs.dependencies]\nsphinx = '*'\n"
    )
    tox = "[testenv]\nextras = {env:TOX_EXTRAS:tests}, yaml\ncommands = pytest\n"
    (tmp_path / "tox.ini").write_text(tox)
    (tmp_path / "setup.cfg").write_text("[options.extras_require]\ntesting = mock\n")
    assert install_plans(tmp_path)[0] == (["testing", "tests", "yaml"], ["pytest-mock", "pytest"])
    (tmp_path / "tox.ini").write_text("not ini [")
    (tmp_path / "pyproject.toml").write_text("not = toml = at all")
    assert install_plans(tmp_path)[0] == (["testing"], ["pytest"])


def test_install_env_falls_back_to_simpler_plans(tmp_path):
    (tmp_path / "requirements").mkdir()
    (tmp_path / "requirements" / "tests.txt").write_text("oldpin==0.1\n")
    commands: list[list[str]] = []

    def flaky(command: list[str]) -> None:
        commands.append(command)
        if "-r" in command:
            raise subprocess.CalledProcessError(1, command)

    install_env(tmp_path, "3.12", run=flaky)
    assert commands[-1][-2:] == ["oldpin", "pytest"] and len(commands) == 3

    def broken(command: list[str]) -> None:
        if "pip" in command:
            raise subprocess.CalledProcessError(1, command)

    with pytest.raises(subprocess.CalledProcessError):
        install_env(tmp_path, "3.12", run=broken)


def test_missing_conftest_imports_are_installed(tmp_path, monkeypatch):
    from issue_to_repro.backtest import checkout as checkout_module
    from issue_to_repro.backtest.checkout import missing_conftest_imports

    monkeypatch.setitem(checkout_module.PACKAGE_FOR_MODULE, "nothere_xyz", "nothere-pkg")
    (tmp_path / "tests").mkdir()
    (tmp_path / "conftest.py").write_text("import json\nfrom hypothesis import settings\n")
    (tmp_path / "tests" / "conftest.py").write_text("import nothere_xyz.a\nfrom . import x\n")
    (tmp_path / "broken").mkdir()
    (tmp_path / "broken" / "conftest.py").write_text("def (")
    assert missing_conftest_imports(tmp_path) == []  # no venv yet
    venv_bin = tmp_path / ".venv" / "bin"
    venv_bin.mkdir(parents=True)
    (venv_bin / "python").symlink_to(sys.executable)
    assert missing_conftest_imports(tmp_path) == ["hypothesis", "nothere_xyz"]
    (tmp_path / "conftest.py").write_text("def (")
    commands: list[list[str]] = []
    install_env(tmp_path, "3.12", run=commands.append)
    assert commands[-1][-1] == "nothere-pkg" and "-e" not in commands[-1]


def test_checkout_dir_and_python(tmp_path):
    case = make_case("a", "b")
    assert checkout_dir(case, tmp_path) == tmp_path / "proj-12"
    assert checkout_python(tmp_path) is None
    venv_bin = tmp_path / ".venv" / "bin"
    venv_bin.mkdir(parents=True)
    os.symlink(sys.executable, venv_bin / "python")
    assert checkout_python(tmp_path) == venv_bin / "python"


def test_sandbox_uses_the_checkouts_own_python(workspace):
    marker = workspace / "used_python.txt"
    venv_bin = workspace / ".venv" / "bin"
    venv_bin.mkdir(parents=True)
    wrapper = venv_bin / "python"
    wrapper.write_text(f'#!/bin/sh\necho venv > "{marker}"\nexec "{sys.executable}" "$@"\n')
    wrapper.chmod(0o755)
    code = "from demo import add\n\ndef test_add():\n    assert add(2, 2) == 4\n"
    assert (
        run_reproduction(str(workspace), "test_issue_repro_9.py", code)["verdict"] == "reproduced"
    )
    assert Path(marker).read_text().strip() == "venv"


def test_docker_sandbox_builds_venvs_on_the_standalone_python(history, tmp_path, monkeypatch):
    from issue_to_repro.backtest import checkout as checkout_module

    repo, base, fix = history
    monkeypatch.setenv("SANDBOX", "docker")
    versions: list[str] = []

    def standalone(version: str) -> str:
        versions.append(version)
        return f"/opt/uv-python/py{version}"

    monkeypatch.setattr(checkout_module, "standalone_python", standalone)
    commands: list[list[str]] = []

    def record(command: list[str]) -> None:
        commands.append(command)
        if command[0] == "git":
            run_checked(command)

    prepare_checkout(repo, make_case(base, fix), tmp_path / "ws", run=record)
    uv_venv = next(c for c in commands if c[:2] == ["uv", "venv"])
    # The history's commits are dated 2020-06-01: the era's Python is 3.9.
    assert versions == ["3.9"]
    assert uv_venv[uv_venv.index("--python") + 1] == "/opt/uv-python/py3.9"


def test_environments_match_the_commit_date(history, tmp_path):
    from datetime import UTC, datetime

    from issue_to_repro.backtest.checkout import commit_date, era_python

    repo, base, fix = history
    assert commit_date(repo, base) == datetime(2020, 6, 1, 12, tzinfo=UTC)
    assert era_python(datetime(2020, 6, 1, tzinfo=UTC)) == "3.9"
    assert era_python(datetime(2023, 3, 1, tzinfo=UTC)) == "3.10"
    assert era_python(datetime(2023, 6, 1, tzinfo=UTC)) == "3.11"
    assert era_python(datetime(2026, 1, 1, tzinfo=UTC)) == "3.12"  # newest one used
    commands: list[list[str]] = []

    def record(command: list[str]) -> None:
        commands.append(command)
        if command[0] == "git":
            run_checked(command)

    prepare_checkout(repo, make_case(base, fix), tmp_path / "ws", run=record)
    install = commands[-1]
    assert install[install.index("--exclude-newer") + 1] == "2020-06-02"
    assert "setuptools=2100-01-01" in install
    assert install[-1] == "setuptools<70"  # a 2020 commit: old pytest needs pkg_resources
    assert commands[-2][commands[-2].index("--python") + 1] == "3.9"


def test_standalone_python_installs_into_the_configured_dir(monkeypatch):
    from issue_to_repro.backtest import checkout as checkout_module

    seen = []
    found = {"path": "/opt/x/cpython-3.12/bin/python3.12"}

    class Done:
        @property
        def stdout(self):
            return found["path"] + "\n"

    def fake_run(cmd, **kwargs):
        env = kwargs["env"]
        seen.append((cmd, env["UV_PYTHON_INSTALL_DIR"], "VIRTUAL_ENV" in env))
        return Done()

    monkeypatch.setenv("VIRTUAL_ENV", "/some/project/.venv")
    monkeypatch.setattr(checkout_module.subprocess, "run", fake_run)
    assert checkout_module.standalone_python("3.12", "/opt/x") == found["path"]
    assert seen[0] == (["uv", "python", "install", "--no-bin", "3.12"], "/opt/x", False)
    assert seen[1][0] == ["uv", "python", "find", "--no-project", "--managed-python", "3.12"]

    # An interpreter outside the install dir (e.g. an active project venv) is an error.
    found["path"] = "/some/project/.venv/bin/python3"
    with pytest.raises(RuntimeError, match="not a standalone Python"):
        checkout_module.standalone_python("3.12", "/opt/x")


def test_a_failed_command_keeps_what_it_printed_on_stdout():
    """redux-toolkit#3778: yarn wrote the reason on stdout and the row said only "exit status 1"."""
    import subprocess

    from issue_to_repro.backtest.checkout import process_output

    exc = subprocess.CalledProcessError(1, ["yarn"], output="YN0001: a package failed", stderr="")
    assert "YN0001" in process_output(exc) and "--- stdout ---" in process_output(exc)
    exc = subprocess.CalledProcessError(1, ["yarn"], output=b"", stderr=b"boom")
    assert process_output(exc) == "boom"
    timeout = subprocess.TimeoutExpired(["yarn"], 5)
    assert "timed out" in process_output(timeout)
