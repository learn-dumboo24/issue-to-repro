"""Run a candidate reproduction test in a checkout and decide whether it really reproduces.

SECURITY: this executes the target repository's code on this machine. Until the Docker /
Cloud Run job sandbox lands, only point it at repositories you trust.
"""

import configparser
import json
import os
import re
import shlex
import shutil
import subprocess
import tempfile
import tomllib
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from enum import StrEnum
from pathlib import Path
from typing import Any

from ..config import get_settings
from . import node
from .isolation import (
    BUILD_MARKER,
    HOST_TIMEOUT_GRACE_S,
    NODE_RUN_SCRIPT,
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
        return node.TEST_NAME, "issue-repro*.test.js, .test.ts or .test.tsx"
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
    if fix_in_progress(root):
        raise ValueError(BUSY.replace("try_fix is running", "try_fix is still applied"))
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(test_code, encoding="utf-8")
    result = _run_repeatedly(root, target)
    if result["verdict"] == str(Verdict.REPRODUCED):
        _add_older_run(root, target, result)
    return result


def check_expected_failure(repo_dir: str, test_relpath: str, marked_code: str) -> dict[str, Any]:
    """Run the test marked as an expected failure where the plain one reproduced, then put the
    plain one back. `passes` is whether every run passed, as it must while the bug is there."""
    root = resolve_checkout(repo_dir)
    target = (root / test_relpath).resolve()
    pattern, described = test_name_rule(root)
    if root not in target.parents or not pattern.match(target.name) or not target.is_file():
        raise ValueError(f"{test_relpath!r} is not an existing {described} in the checkout")
    plain = target.read_text(encoding="utf-8")
    try:
        target.write_text(marked_code, encoding="utf-8")
        runs = list(_run_repeatedly(root, target)["runs"])
    finally:
        target.write_text(plain, encoding="utf-8")
    return {"runs": runs, "passes": bool(runs) and all(r == "passed" for r in runs)}


def run_on_older(
    root: Path, target: Path
) -> tuple[node.OlderVersion, list[RunOutcome], str] | None:
    """Run the test on the older framework the project's CI also covers (React 17 for jotai on
    React 18), when the checkout was set up with it; None otherwise."""
    older = node.older_version(root)  # None for a Python checkout, which has no node_modules
    if older is None:
        return None
    settings = get_settings()
    outcomes: list[RunOutcome] = []
    output = ""
    for _ in range(settings.repro_runs):
        outcome, output = _run_node_once(root, target, settings.test_timeout_s, older=older)
        outcomes.append(outcome)
        if outcome not in (RunOutcome.FAILED, RunOutcome.PASSED):
            break
    return older, outcomes, output


def rerun_on_older(repo_dir: str, test_relpath: str) -> list[str] | None:
    """The runs of an existing test on the older framework, for the fix check; None without one."""
    root = resolve_checkout(repo_dir)
    found = run_on_older(root, (root / test_relpath).resolve())
    return None if found is None else [str(o) for o in found[1]]


def _add_older_run(root: Path, target: Path, result: dict[str, Any]) -> None:
    """Run a reproduced test once on the older framework too, and say what that shows."""
    found = run_on_older(root, target)
    if found is None:
        return
    older, outcomes, output = found
    result["older"] = {"version": older.label, "runs": [str(o) for o in outcomes]}
    if outcomes[-1] is RunOutcome.PASSED:
        said = (
            f"On {older.label}, which the project's CI also runs, the test passes on this code: "
            "the bug shows only on the newer version. That is fine for a regression test."
        )
    elif outcomes[-1] is RunOutcome.FAILED:
        said = (
            f"It also fails on {older.label}, which the project's CI also runs. A right test must "
            f"pass there once the bug is fixed: try_fix runs the test with a fix on both versions."
        )
    else:
        first = node.failure_summary(output).strip().splitlines()[:1]
        said = f"It could not run on {older.label} ({first[0] if first else outcomes[-1]})."
    note = result.get("note")
    result["note"] = f"{note} {said}" if note else said


# Node options from the host (a proxy CA flag, a memory cap) are not the project's, and some
# are refused in worker threads, which old vitest uses for every test file. CI is left out
# too: a test run should see what a developer's run sees, and some projects resolve their
# own package to a build that only CI makes (immutable-js maps 'immutable' to dist/ when CI
# is set). Watch mode is already off: jest gets --ci and vitest runs with `run`.
HOST_NODE_VARIABLES = ("NODE_OPTIONS", "CI")


def node_test_env() -> dict[str, str]:
    """The environment for a JavaScript test run: the host's, minus its Node options and CI."""
    env = {k: v for k, v in os.environ.items() if k not in HOST_NODE_VARIABLES}
    return {**env, "FORCE_COLOR": "0", "NO_COLOR": "1"}


def rerun_test(repo_dir: str, test_relpath: str) -> dict[str, Any]:
    """Run an existing reproduction test again (e.g. after applying the real fix)."""
    root = resolve_checkout(repo_dir)
    target = (root / test_relpath).resolve()
    pattern, described = test_name_rule(root)
    if root not in target.parents or not pattern.match(target.name) or not target.is_file():
        raise ValueError(f"{test_relpath!r} is not an existing {described} in the checkout")
    return _run_repeatedly(root, target)


# One try_fix at a time per checkout: two side by side mixed their edits, and one was left in
# redux-toolkit#4749's checkout. The lock holds the process id, so a lock left by a process that
# died is taken over.
FIX_LOCK = ".issue-repro-try-fix.lock"
BUSY = (
    "Another try_fix is running on this checkout. Wait for its answer and then call again: two "
    "at once would mix their edits."
)


def _lock_holder(lock: Path) -> int | None:
    try:
        pid = int(lock.read_text(encoding="utf-8").strip() or 0)
    except (OSError, ValueError):
        return None
    if pid <= 0:
        return None
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return None
    except PermissionError:
        return pid
    return pid


@contextmanager
def fix_lock(root: Path) -> Iterator[None]:
    """Hold the checkout's try_fix lock, or raise ValueError while another holds it."""
    lock = root / FIX_LOCK
    for _ in range(2):
        try:
            fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            break
        except FileExistsError:
            if _lock_holder(lock) is not None:
                raise ValueError(BUSY) from None
            lock.unlink(missing_ok=True)  # left by a process that died
    else:
        raise ValueError(BUSY)
    try:
        os.write(fd, str(os.getpid()).encode())
        os.close(fd)
        yield
    finally:
        lock.unlink(missing_ok=True)


def fix_in_progress(root: Path) -> bool:
    lock = root / FIX_LOCK
    return lock.is_file() and _lock_holder(lock) is not None


MAX_FIX_EDITS = 5
MAX_FIX_CHARS = 4_000
FIX_OFF_LIMITS = ("node_modules", ".git", ".venv")


def try_fix(repo_dir: str, test_relpath: str, edits: list[dict[str, str]]) -> dict[str, Any]:
    """Apply a small candidate fix to the code, run the existing reproduction test with it, then
    undo the fix. A right reproduction passes with a right fix; one that still fails, or that a
    wrong fix also makes pass, tests something else. The open bugs run settled both of its
    finalists this way.

    `edits` is a list of {path, old, new}: `old` must occur exactly once in the file at `path`,
    and is replaced by `new`. The test file itself cannot be edited."""
    root = resolve_checkout(repo_dir)
    target = (root / test_relpath).resolve()
    pattern, described = test_name_rule(root)
    if root not in target.parents or not pattern.match(target.name) or not target.is_file():
        raise ValueError(f"{test_relpath!r} is not an existing {described} in the checkout")
    with fix_lock(root):
        return _try_fix(root, target, edits)


def _try_fix(root: Path, target: Path, edits: list[dict[str, str]]) -> dict[str, Any]:
    if not isinstance(edits, list) or not 1 <= len(edits) <= MAX_FIX_EDITS:
        raise ValueError(f"give between 1 and {MAX_FIX_EDITS} edits")
    if sum(len(str(e.get("new", ""))) for e in edits) > MAX_FIX_CHARS:
        raise ValueError(f"a fix to try is small: at most {MAX_FIX_CHARS} characters of new code")
    originals: dict[Path, str] = {}
    try:
        for edit in edits:
            path = (root / str(edit.get("path", ""))).resolve()
            relative = path.relative_to(root) if root in path.parents else None
            if (
                relative is None
                or not path.is_file()
                or path == target
                or relative.parts[0] in FIX_OFF_LIMITS
            ):
                raise ValueError(f"{edit.get('path')!r} is not a source file of the checkout")
            text = path.read_text(encoding="utf-8")
            old, new = str(edit.get("old", "")), str(edit.get("new", ""))
            if not old or text.count(old) != 1:
                raise ValueError(f"`old` must occur exactly once in {edit.get('path')}")
            originals.setdefault(path, text)
            path.write_text(text.replace(old, new, 1), encoding="utf-8")
        result = _run_repeatedly(root, target)
        passes = result["verdict"] == str(Verdict.NOT_REPRODUCED)
        older = run_on_older(root, target) if passes else None
    finally:
        for path, text in originals.items():
            path.write_text(text, encoding="utf-8")
    answer = {
        "passes_with_fix": passes,
        "verdict_with_fix": result["verdict"],
        "runs": result["runs"],
        "last_output_tail": result["last_output_tail"],
        "note": "The fix was undone; the checkout is as it was.",
    }
    if older is not None:
        version, outcomes, output = older
        held = all(o is RunOutcome.PASSED for o in outcomes)
        answer["older"] = {"version": version.label, "runs": [str(o) for o in outcomes]}
        if not held and RunOutcome.FAILED in outcomes:
            answer["passes_with_fix"] = False
            answer["note"] += (
                f" With this fix the test passes on the checkout's version but fails on "
                f"{version.label}, which the project's CI also runs: it asserts something only "
                "the newer version does. " + node.failure_summary(output)[-600:]
            )
    return answer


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
    notes: list[str] = []
    zone_note = _check_other_zones(root, target, outcomes, settings.test_timeout_s)
    if zone_note:
        notes.append(zone_note)
    result: dict[str, Any] = {
        "verdict": str(combine(outcomes)),
        "runs": [str(o) for o in outcomes],
        "test_path": str(target.relative_to(root)),
        "last_output_tail": output[-OUTPUT_TAIL_CHARS:],
    }
    if RunOutcome.PARTIAL in outcomes:
        notes.append(
            "Some tests in the file passed on the current code. Every test must fail because of "
            "the reported bug: remove tests that pass, and never assert the current, buggy behaviour."
        )
    catch_all = _catch_all_note(target)
    if catch_all:
        notes.append(catch_all)
    either = _either_or_note(target)
    if either:
        notes.append(either)
    versions = node.older_versions_note(root) if node.is_node_checkout(root) else None
    if versions and RunOutcome.FAILED in outcomes:
        notes.append(versions)
    if notes:
        result["note"] = " ".join(notes)
    return result


# A test that accepts any error passes when the code is broken in some other way.
CATCH_ALL = re.compile(
    r"\.toThrow(?:Error)?\(\s*\)"
    r"|catch\s*(?:\(\s*\w*\s*\))?\s*\{\s*(?:return\b|expect\(\s*\w+\s*\)\.toBeInstanceOf\(\s*Error\s*\))"
    r"|instanceof\s+Error\s*\|\|"
    r"|pytest\.raises\(\s*(?:Base)?Exception\s*[,)]"
)


# A test that passes on two different outcomes: a result checked against a list of accepted
# ones (zod#2734 took symbol keys kept or refused), an error that may be thrown or only logged
# (jotai#1347), or an error accepted as an alternative to a value.
EITHER_OR = re.compile(
    r"expect\(\s*\[[^\]]*\]\s*\)\.toContain(?:Equal)?\("
    r"|\.toBeOneOf\(|\.toSatisfyAny\("
    r"|\|\|\s*[\w.]+\s+instanceof\s+\w*Error\b"
)
CONSOLE_SPY = re.compile(r"spyOn\(\s*console\s*,\s*['\"](?:error|warn)['\"]")


def _either_or_note(target: Path) -> str | None:
    try:
        code = target.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return None
    if not (EITHER_OR.search(code) or (CONSOLE_SPY.search(code) and "catch" in code)):
        return None
    return (
        "The test looks like it passes on more than one outcome (a list of accepted results, an "
        "error thrown or only logged, an error or a value). That is right only when the issue "
        "allows both fixes; the reviewer then names, in `tighten`, the assertion the maintainer "
        "tightens once they choose."
    )


def _catch_all_note(target: Path) -> str | None:
    try:
        code = target.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return None
    if not CATCH_ALL.search(code):
        return None
    return (
        "The test accepts any error (a bare toThrow(), a catch that passes on any exception, or "
        "`instanceof Error ||`), so it also passes when the code breaks some other way. Match the "
        "error the issue is about by its type or message, or assert the behaviour the reporter "
        "describes."
    )


def _check_other_zones(
    root: Path, target: Path, outcomes: list[RunOutcome], timeout_s: int
) -> str | None:
    """Run a date or time test once more in other system time zones; a different outcome joins
    `outcomes`, so the verdict becomes flaky. Returns what to tell the agents, if anything."""
    if not node.is_node_checkout(root) or len(set(outcomes)) != 1:
        return None
    if outcomes[0] not in (RunOutcome.FAILED, RunOutcome.PASSED):
        return None
    try:
        code = target.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return None
    if not node.is_time_test(root, code):
        return None
    main = node.project_zone(root)
    for zone in node.extra_zones(root, main):
        outcome, output = _run_node_once(root, target, timeout_s, zone=zone)
        if outcome is outcomes[0]:
            continue
        outcomes.append(outcome)
        return (
            f"The test {outcomes[0]} in the project's time zone ({main or 'the system default'}) "
            f"but {outcome} in {zone}, so its result depends on the machine's time zone. Do not "
            "set process.env.TZ in the test; pass a zone through the library's own API or mock "
            "Date.prototype.getTimezoneOffset, so it gives the same result everywhere.\n"
            + node.failure_summary(output, limit=1_500)
        )
    return None


def _run_once(root: Path, target: Path, timeout_s: int) -> tuple[RunOutcome, str]:
    if node.is_node_checkout(root):
        return _run_node_once(root, target, timeout_s)
    # Coverage is off: a reproduction needs none, and pytest-cov writes its data file into the
    # checkout, which the Docker sandbox mounts read-only.
    base = ["-p", "no:cov"]
    kept = addopts_without_coverage(root)
    if kept is not None:
        base += ["-o", f"addopts={kept}"]
    outcome, output = _run_pytest_once(root, target, timeout_s, base)
    options = addopts_without(root, unrecognized_arguments(output), kept)
    if outcome is RunOutcome.ERROR and options is not None:
        # The project's addopts name a plugin its test environment lacks: run again without just
        # those options, and say so in the output.
        retry = ["-p", "no:cov", "-o", f"addopts={options}"]
        outcome, output = _run_pytest_once(root, target, timeout_s, retry)
        note = f"[ran with addopts={options!r}: the rest need a plugin that is not installed]"
        output = f"{note}\n{output}"
    return outcome, output


# pytest-cov's options; those marked take a value, given as `--opt value` or `--opt=value`.
_COVERAGE_OPTIONS = {"--cov": True, "--cov-report": True, "--cov-config": True,
                     "--cov-fail-under": True, "--cov-append": False, "--cov-branch": False,
                     "--cov-context": True, "--no-cov": False, "--no-cov-on-fail": False}  # fmt: skip


def addopts_without_coverage(root: Path) -> str | None:
    """The project's addopts minus pytest-cov's options, or None if they have none."""
    addopts = project_addopts(root)
    if not addopts:
        return None
    try:
        tokens = shlex.split(addopts)
    except ValueError:
        return None
    kept: list[str] = []
    skip_value = False
    for token in tokens:
        if skip_value:
            skip_value = False
            if not token.startswith("-"):
                continue
        name = token.split("=", 1)[0]
        if name in _COVERAGE_OPTIONS:
            skip_value = _COVERAGE_OPTIONS[name] and "=" not in token
            continue
        kept.append(token)
    return shlex.join(kept) if len(kept) < len(tokens) else None


# pytest's usage error for options it does not know, e.g. from addopts naming a missing plugin.
_UNRECOGNIZED = re.compile(r"error: unrecognized arguments: (.+)")


def unrecognized_arguments(output: str) -> list[str]:
    found = _UNRECOGNIZED.search(output)
    return shlex.split(found.group(1)) if found else []


def project_addopts(root: Path) -> str | None:
    """The addopts of the project's pytest configuration, in pytest's order of precedence."""
    for name in ("pytest.ini", ".pytest.ini"):
        path = root / name
        if path.is_file():
            return _ini_addopts(path, "pytest")
    pyproject = root / "pyproject.toml"
    if pyproject.is_file():
        try:
            data = tomllib.loads(pyproject.read_text(encoding="utf-8"))
        except tomllib.TOMLDecodeError:
            data = {}
        options = data.get("tool", {}).get("pytest", {}).get("ini_options")
        if isinstance(options, dict):
            value = options.get("addopts")
            return " ".join(value) if isinstance(value, list) else value
    for name, section in (("tox.ini", "pytest"), ("setup.cfg", "tool:pytest")):
        path = root / name
        if path.is_file():
            found = _ini_addopts(path, section)
            if found is not None:
                return found
    return None


def _ini_addopts(path: Path, section: str) -> str | None:
    config = configparser.ConfigParser(interpolation=None)
    try:
        config.read(path, encoding="utf-8")
    except configparser.Error:
        return None
    if config.has_option(section, "addopts"):
        return " ".join(config.get(section, "addopts").split())
    return None


def addopts_without(root: Path, unknown: list[str], addopts: str | None = None) -> str | None:
    """The addopts (by default the project's) minus the options pytest did not recognize, or
    None if none of the unrecognized options come from them (a rerun would fail the same way)."""
    addopts = addopts if addopts is not None else project_addopts(root)
    if not unknown or not addopts:
        return None
    try:
        tokens = shlex.split(addopts)
    except ValueError:
        return None
    kept = [token for token in tokens if token not in unknown]
    if len(kept) == len(tokens):
        return None
    return shlex.join(kept)


def _run_pytest_once(
    root: Path, target: Path, timeout_s: int, options: list[str] | None = None
) -> tuple[RunOutcome, str]:
    settings = get_settings()
    if settings.sandbox == "docker":
        name = container_name()
        command = docker_command(root, target, settings, name, timeout_s, options)
        host_timeout = timeout_s + HOST_TIMEOUT_GRACE_S
    else:
        name = None
        command = pytest_command(checkout_python(root), target, options)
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


def _run_node_once(
    root: Path,
    target: Path,
    timeout_s: int,
    zone: str | None = None,
    older: node.OlderVersion | None = None,
) -> tuple[RunOutcome, str]:
    """One run with the project's own runner, config file and time zone (`zone` overrides it)."""
    package = node.test_package(root, target)
    fw = node.framework(package) or node.project_framework(root)
    if fw is None:
        return (
            RunOutcome.ERROR,
            "no vitest or jest in package.json: this project's tests are not supported",
        )
    try:
        wrong = node.wrong_runner_note(fw, target.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError):
        wrong = None
    if wrong:
        return RunOutcome.INVALID, wrong
    entry = os.path.relpath(node.framework_entry(package, fw, root), package)
    relpath = str(target.relative_to(package))
    flags = node.node_flags(package) or node.node_flags(root)
    args = [*flags, entry, *node.test_arguments(fw, relpath, node.test_config(package, fw))]
    zone = zone or node.project_zone(package) or node.project_zone(root)
    env = {"TZ": zone} if zone else {}
    owner = node.owning_package(root, target)
    # Builds made in place (the local sandbox) are marked, and rebuilt once a trial fix or the
    # real fix changes the package; the Docker sandbox builds in a fresh copy every time.
    in_place = get_settings().sandbox != "docker" and older is None
    stale = (
        [os.path.relpath(p, package) for p in node.stale_builds(root, owner)] if in_place else []
    )
    done = _node_exec(
        root, package, args, timeout_s, bool(stale), env, stale or (".",), older=older
    )
    if isinstance(done, tuple):
        return done
    if stale and done.returncode != BUILD_FAILED:
        _mark_built(package, stale)
    output = done.stdout + "\n" + done.stderr
    outcome = RunOutcome(node.classify(done.returncode, output))
    builds = _builds(root, package, owner)
    if outcome in (RunOutcome.INVALID, RunOutcome.ERROR) and builds and CANNOT_FIND.search(output):
        built = _node_exec(root, package, args, timeout_s, True, env, builds, older=older)
        if isinstance(built, tuple):
            return built
        done = built
        if in_place and done.returncode != BUILD_FAILED:
            _mark_built(package, [d for d in builds if d != "."])
        output = done.stdout + "\n" + done.stderr
        outcome = RunOutcome(node.classify(done.returncode, output))
    if done.returncode == BUILD_FAILED:
        outcome = RunOutcome.ERROR
        output += "\nThe package's build script failed, so it cannot be imported by name."
    summary = node.failure_summary(output) + _stderr_tail(done.stderr, outcome)
    if outcome is RunOutcome.PASSED:
        errors = _type_errors(root, target, timeout_s)
        if errors:
            outcome = RunOutcome.FAILED
            summary += (
                "\nThe runtime tests passed, but tsc finds type errors in the test file, so "
                "the run counts as failed:\n"
            )
            summary += "\n".join(errors[:20])
    return outcome, summary


def _type_errors(root: Path, target: Path, timeout_s: int) -> list[str]:
    """For a test file with type assertions, tsc's errors inside it (see node.TYPE_ASSERTION)."""
    try:
        if not node.is_type_test(target.read_text(encoding="utf-8")):
            return []
    except (OSError, UnicodeDecodeError):
        return []
    base = node.tsconfig_for(root, target)
    tsc = node.bin_script(target.parent, "typescript", root, "tsc")
    if base is None or tsc is None:
        return []
    config = base.parent / node.TYPE_CHECK_CONFIG
    config.write_text(json.dumps(node.type_check_config(base, target), indent=2))
    try:
        entry = os.path.relpath(tsc, base.parent)
        done = _node_exec(
            root, base.parent, [entry, "-p", config.name, "--pretty", "false"], timeout_s
        )
    finally:
        config.unlink(missing_ok=True)
    if isinstance(done, tuple):
        return []
    return node.type_errors(done.stdout + "\n" + done.stderr, base.parent, target)


# A test can fail to load only because the package it imports by name is not built yet.
CANNOT_FIND = re.compile(
    r"Cannot find module|ERR_MODULE_NOT_FOUND|Failed to resolve (?:import|entry)"
)
BUILD_FAILED = 97


def _mark_built(package: Path, dirs: Sequence[str]) -> None:
    for folder in dirs:
        (package / folder / node.BUILT_MARKER).write_text("", encoding="utf-8")


def _builds(root: Path, package: Path, owner: Path | None = None) -> list[str]:
    """The folders to build, relative to `package` (where the test runs from), before a test that
    cannot find a module: unbuilt workspace packages that `owner` (the package the test sits in,
    `package` by default) depends on, then its own, when set up as needing it."""
    siblings = node.sibling_builds(root, owner or package)
    dirs = [os.path.relpath(p, package) for p in siblings]
    if (root / BUILD_MARKER).is_file():
        dirs.append(".")
    return dirs


def _build_then(node_path: str, args: list[str], dirs: Sequence[str] = (".",)) -> list[str]:
    """`node <args>` after each folder's build (npm run build, with the Node it was set up
    with), in order; a failed build exits with BUILD_FAILED and its output on stderr."""
    npm = str(Path(node_path).resolve().parent.parent / "lib" / "node_modules" / "npm" / "bin")
    builds = " && ".join(
        f'(cd {shlex.quote(d)} && "$0" "{npm}/npm-cli.js" run build)' for d in dirs
    )
    script = (
        f"{{ {builds}; }} >/tmp/issue-repro-build.log 2>&1 "
        f"|| {{ cat /tmp/issue-repro-build.log >&2; exit {BUILD_FAILED}; }}; "
        'exec "$0" "$@"'
    )
    return ["sh", "-c", script, node_path, *args]


def _node_exec(
    root: Path,
    cwd: Path,
    args: list[str],
    timeout_s: int,
    build_first: bool = False,
    env: dict[str, str] | None = None,
    build_dirs: Sequence[str] = (".",),
    older: node.OlderVersion | None = None,
) -> subprocess.CompletedProcess[str] | tuple[RunOutcome, str]:
    """Run `node <args>` from `cwd` in the sandbox, with `env` added; a timeout comes back as an
    outcome. With `older`, the run uses that older framework in place of the checkout's own: in a
    copy of the checkout, as every Docker run is, so the checkout itself never changes."""
    settings = get_settings()
    inner = (
        _build_then(node_binary(root), args, build_dirs)
        if build_first
        else [node_binary(root), *args]
    )
    env = dict(env or {})
    if older is not None:
        env |= {"OVERRIDE": str(older.path), "OVERRIDE_NAMES": " ".join(older.packages)}
    name = None
    copy = None
    subdir = str(cwd.relative_to(root)) if cwd != root else "."
    if settings.sandbox == "docker":
        name = container_name()
        command = node_docker_command(root, inner, settings, name, timeout_s, subdir, env)
        host_timeout = timeout_s + HOST_TIMEOUT_GRACE_S
    elif older is not None:
        copy = tempfile.mkdtemp(prefix="issue-repro-older-")
        env |= {"W": copy, "CHECKOUT": str(root), "SUBDIR": subdir}
        command, host_timeout = ["sh", "-c", NODE_RUN_SCRIPT, "sh", *inner], timeout_s
    else:
        command, host_timeout = inner, timeout_s
    try:
        done = subprocess.run(
            command,
            check=False,
            cwd=cwd,
            capture_output=True,
            text=True,
            timeout=host_timeout,
            env={**node_test_env(), **env},
        )
    except subprocess.TimeoutExpired as exc:
        partial = exc.stdout or ""
        if isinstance(partial, bytes):
            partial = partial.decode(errors="replace")
        if name:
            partial += _remove_container(name)
        return RunOutcome.TIMEOUT, partial + f"\n[timed out after {host_timeout}s]"
    finally:
        if copy is not None:
            shutil.rmtree(copy, ignore_errors=True)
    if name and done.returncode in TIMEOUT_EXIT_CODES:
        output = done.stdout + "\n" + done.stderr
        return RunOutcome.TIMEOUT, output + f"\n[timed out after {timeout_s}s in the sandbox]"
    return done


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
