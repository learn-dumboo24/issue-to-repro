"""Run a candidate reproduction test in a checkout and decide whether it really reproduces.

SECURITY: this executes the target repository's code on this machine. Until the Docker /
Cloud Run job sandbox lands, only point it at repositories you trust.
"""

import os
import re
import subprocess
from enum import StrEnum
from pathlib import Path
from typing import Any

from ..config import get_settings
from . import node
from .isolation import (
    HOST_TIMEOUT_GRACE_S,
    TIMEOUT_EXIT_CODES,
    checkout_python,
    container_name,
    docker_command,
    node_binary,
    node_docker_command,
    pytest_command,
)
from .workspace import resolve_checkout

TEST_NAME = re.compile(r"^test_issue_repro[A-Za-z0-9_]*\.py$")
# A run that fails for one of these reasons is a broken test, not a reproduced bug.
WRONG_REASON = re.compile(
    r"fixture '[^']+' not found|^E\s+(ModuleNotFoundError|ImportError|SyntaxError|IndentationError)\b",
    re.MULTILINE,
)
# pytest's summary line when some tests failed and others passed, e.g. "1 failed, 1 passed in 0.1s".
SOME_PASSED = re.compile(
    r"^(?=.*\b\d+ failed\b)(?=.*\b\d+ x?passed\b).*\bin [\d.]+s\b", re.MULTILINE
)
# Evidence that pytest itself reported a failing test, from its summary line or its short test
# summary. Exit code 1 alone is not enough: a crash at startup (say, an import error inside
# pytest) also exits with 1, and must never count as a reproduced bug.
REPORTED_FAILURE = re.compile(r"\b\d+ failed\b|^FAILED \S", re.MULTILINE)
OUTPUT_TAIL_CHARS = 4_000


class RunOutcome(StrEnum):
    FAILED = "failed"  # test ran and failed: candidate reproduction
    PASSED = "passed"  # bug not reproduced
    INVALID = "invalid"  # failed for the wrong reason (collection, import, fixture)
    PARTIAL = "partial"  # some tests failed but others passed on the same code
    TIMEOUT = "timeout"
    ERROR = "error"  # pytest internal or usage error


class Verdict(StrEnum):
    REPRODUCED = "reproduced"  # failed, for the right reason, on every run
    NOT_REPRODUCED = "not_reproduced"
    FLAKY = "flaky"
    INVALID = "invalid"
    ERROR = "error"


def classify_run(returncode: int, output: str) -> RunOutcome:
    """Map one pytest exit code + output to an outcome (exit codes per pytest docs)."""
    if returncode == 0:
        return RunOutcome.PASSED
    if returncode == 1:
        if WRONG_REASON.search(output):
            return RunOutcome.INVALID
        if not REPORTED_FAILURE.search(output):
            return RunOutcome.ERROR
        # A test that passes on the buggy code shows nothing about the bug, and one asserting the
        # current behaviour would fail once the bug is fixed: every test in the file must fail.
        return RunOutcome.PARTIAL if SOME_PASSED.search(output) else RunOutcome.FAILED
    if returncode in (2, 5):  # collection errors / interrupted, or no tests collected
        return RunOutcome.INVALID
    return RunOutcome.ERROR


def combine(outcomes: list[RunOutcome]) -> Verdict:
    """Fold per-run outcomes into one verdict."""
    if not outcomes:
        raise ValueError("no runs to combine")
    kinds = set(outcomes)
    if kinds & {RunOutcome.INVALID, RunOutcome.PARTIAL}:
        return Verdict.INVALID
    if kinds & {RunOutcome.TIMEOUT, RunOutcome.ERROR}:
        return Verdict.ERROR
    if kinds == {RunOutcome.FAILED}:
        return Verdict.REPRODUCED
    if kinds == {RunOutcome.PASSED}:
        return Verdict.NOT_REPRODUCED
    return Verdict.FLAKY


def test_name_rule(root: Path) -> tuple[re.Pattern[str], str]:
    """The file-name rule for reproduction tests in this checkout, and how to say it."""
    if node.is_node_checkout(root):
        return node.TEST_NAME, "issue-repro*.test.js or issue-repro*.test.ts"
    return TEST_NAME, "test_issue_repro*.py"


def run_reproduction(repo_dir: str, test_relpath: str, test_code: str) -> dict[str, Any]:
    """Write `test_code` to `test_relpath` in the checkout, run it N times, return the verdict.

    `test_relpath` must be a repo-relative file named test_issue_repro*.py (Python) or
    issue-repro*.test.js / .ts (JavaScript and TypeScript).
    """
    root = resolve_checkout(repo_dir)
    target = (root / test_relpath).resolve()
    pattern, described = test_name_rule(root)
    if root not in target.parents or not pattern.match(target.name):
        raise ValueError(f"test_relpath must be a file named {described} inside the checkout")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(test_code, encoding="utf-8")
    return _run_repeatedly(root, target)


# Node options from the host (a proxy CA flag, a memory cap) are not the project's, and some
# are refused in worker threads, which old vitest uses for every test file.
HOST_NODE_VARIABLES = ("NODE_OPTIONS",)


def node_test_env() -> dict[str, str]:
    """The environment for a JavaScript test run: the host's, minus its Node options."""
    env = {k: v for k, v in os.environ.items() if k not in HOST_NODE_VARIABLES}
    return {**env, "CI": "true", "FORCE_COLOR": "0", "NO_COLOR": "1"}


def rerun_test(repo_dir: str, test_relpath: str) -> dict[str, Any]:
    """Run an existing reproduction test again (e.g. after applying the real fix)."""
    root = resolve_checkout(repo_dir)
    target = (root / test_relpath).resolve()
    pattern, described = test_name_rule(root)
    if root not in target.parents or not pattern.match(target.name) or not target.is_file():
        raise ValueError(f"{test_relpath!r} is not an existing {described} in the checkout")
    return _run_repeatedly(root, target)


def _run_repeatedly(root: Path, target: Path) -> dict[str, Any]:
    settings = get_settings()
    outcomes: list[RunOutcome] = []
    output = ""
    for _ in range(settings.repro_runs):
        outcome, output = _run_once(root, target, settings.test_timeout_s)
        outcomes.append(outcome)
        if outcome in (
            RunOutcome.INVALID,
            RunOutcome.PARTIAL,
            RunOutcome.ERROR,
            RunOutcome.TIMEOUT,
        ):
            break  # later runs cannot change the verdict
    result: dict[str, Any] = {
        "verdict": str(combine(outcomes)),
        "runs": [str(o) for o in outcomes],
        "test_path": str(target.relative_to(root)),
        "last_output_tail": output[-OUTPUT_TAIL_CHARS:],
    }
    if RunOutcome.PARTIAL in outcomes:
        result["note"] = (
            "Some tests in the file passed on the current code. Every test must fail because of "
            "the reported bug: remove tests that pass, and never assert the current, buggy behaviour."
        )
    return result


def _run_once(root: Path, target: Path, timeout_s: int) -> tuple[RunOutcome, str]:
    if node.is_node_checkout(root):
        return _run_node_once(root, target, timeout_s)
    settings = get_settings()
    if settings.sandbox == "docker":
        name = container_name()
        command = docker_command(root, target, settings, name, timeout_s)
        host_timeout = timeout_s + HOST_TIMEOUT_GRACE_S
    else:
        name = None
        command = pytest_command(checkout_python(root), target)
        host_timeout = timeout_s
    try:
        # check=False: a failing test is an expected outcome, classified below.
        done = subprocess.run(
            command,
            check=False,
            cwd=root,
            capture_output=True,
            text=True,
            timeout=host_timeout,
            # No bytecode cache: after the fix is applied, a same-size source file edited within
            # the same second would otherwise run from stale .pyc files.
            env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
        )
    except subprocess.TimeoutExpired as exc:
        partial = exc.stdout or ""
        if isinstance(partial, bytes):
            partial = partial.decode(errors="replace")
        if name:
            partial += _remove_container(name)
        return RunOutcome.TIMEOUT, partial + f"\n[timed out after {host_timeout}s]"
    output = done.stdout + done.stderr
    if name and done.returncode in TIMEOUT_EXIT_CODES:
        return RunOutcome.TIMEOUT, output + f"\n[timed out after {timeout_s}s in the sandbox]"
    return classify_run(done.returncode, output), output


def _run_node_once(root: Path, target: Path, timeout_s: int) -> tuple[RunOutcome, str]:
    settings = get_settings()
    package = node.test_package(root, target)
    fw = node.framework(package) or node.project_framework(root)
    if fw is None:
        return (
            RunOutcome.ERROR,
            "no vitest or jest in package.json: this project's tests are not supported",
        )
    entry = os.path.relpath(node.framework_entry(package, fw, root), package)
    relpath = str(target.relative_to(package))
    subdir = str(package.relative_to(root)) if package != root else "."
    inner = [node_binary(root), entry, *node.test_arguments(fw, relpath)]
    name = None
    if settings.sandbox == "docker":
        name = container_name()
        command = node_docker_command(root, inner, settings, name, timeout_s, subdir)
        host_timeout = timeout_s + HOST_TIMEOUT_GRACE_S
    else:
        command, host_timeout = inner, timeout_s
    try:
        done = subprocess.run(
            command,
            check=False,
            cwd=package,
            capture_output=True,
            text=True,
            timeout=host_timeout,
            env=node_test_env(),
        )
    except subprocess.TimeoutExpired as exc:
        partial = exc.stdout or ""
        if isinstance(partial, bytes):
            partial = partial.decode(errors="replace")
        if name:
            partial += _remove_container(name)
        return RunOutcome.TIMEOUT, partial + f"\n[timed out after {host_timeout}s]"
    output = done.stdout + "\n" + done.stderr
    if name and done.returncode in TIMEOUT_EXIT_CODES:
        return RunOutcome.TIMEOUT, output + f"\n[timed out after {timeout_s}s in the sandbox]"
    outcome = RunOutcome(node.classify(done.returncode, output))
    return outcome, node.failure_summary(output) + _stderr_tail(done.stderr, outcome)


def _stderr_tail(stderr: str, outcome: RunOutcome) -> str:
    """For a run that broke, the end of stderr says why (a config or import error)."""
    if outcome in (RunOutcome.INVALID, RunOutcome.ERROR) and stderr.strip():
        return "\n--- stderr ---\n" + stderr[-1_500:]
    return ""


def _remove_container(name: str) -> str:
    """Force-remove a container left running after a host-side timeout; report the outcome."""
    done = subprocess.run(
        ["docker", "rm", "-f", name], check=False, capture_output=True, text=True, timeout=60
    )
    status = "removed" if done.returncode == 0 else f"could not remove: {done.stderr.strip()}"
    return f"\n[container {name} {status}]"
