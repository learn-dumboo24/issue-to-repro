"""Prepare a checkout of one backtest case: a git worktree at the buggy commit with its own
virtualenv, so the target's tests run against the target's code and dependencies."""

import ast
import configparser
import os
import re
import shutil
import subprocess
import tomllib
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from ..config import get_settings
from ..tools.node import is_node_checkout
from .dataset import Case
from .node_env import install_node_env

PYTHON_VERSION = "3.12"
REPO_NAME = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")

TEST_GROUPS = ("tests", "test", "testing")
REQUIREMENTS_FILES = (
    "requirements/tests.txt",
    "requirements/test.txt",
    "requirements-test.txt",
    "requirements-tests.txt",
    "test-requirements.txt",
    "tests/requirements.txt",
)
# Unpinned sources of the same lists (pip-tools); tried first, since old pins can fail to build.
REQUIREMENTS_IN = ("requirements/tests.in", "requirements/test.in")
Runner = Callable[[list[str]], None]


def run_checked(command: list[str]) -> None:
    subprocess.run(command, check=True, capture_output=True, text=True)


def checkout_dir(case: Case, workspace_root: str | Path) -> Path:
    return Path(workspace_root) / f"{case.repo.split('/')[1]}-{case.issue_number}"


def standalone_python(version: str = PYTHON_VERSION, install_dir: str | None = None) -> str:
    """Install (if needed) and return uv's standalone CPython in `install_dir`.

    The docker sandbox mounts this directory into the container, so checkouts built on it need
    nothing installed inside the container.
    """
    install_dir = install_dir or get_settings().python_install_dir
    # Without VIRTUAL_ENV and with --no-project: inside `uv run`, uv would otherwise return the
    # active project venv's interpreter instead of the standalone one.
    env = {k: v for k, v in os.environ.items() if k != "VIRTUAL_ENV"}
    env["UV_PYTHON_INSTALL_DIR"] = install_dir
    subprocess.run(
        ["uv", "python", "install", "--no-bin", version],
        check=True,
        capture_output=True,
        text=True,
        env=env,
    )
    found = subprocess.run(
        ["uv", "python", "find", "--no-project", "--managed-python", version],
        check=True,
        capture_output=True,
        text=True,
        env=env,
    )
    python = found.stdout.strip()
    root = Path(install_dir).resolve()
    if root not in Path(python).resolve().parents:
        raise RuntimeError(f"uv returned {python!r}, which is not a standalone Python in {root}")
    return python


def prepare_checkout(
    source: str | Path,
    case: Case,
    workspace_root: str | Path,
    python: str | None = None,
    run: Runner = run_checked,
) -> Path:
    """Create (or recreate) the case's worktree at `base_commit` and install its environment.

    With SANDBOX=docker the virtualenv is built on uv's standalone Python; otherwise on any
    Python `PYTHON_VERSION` uv can find.
    """
    target = checkout_dir(case, workspace_root)
    return prepare_worktree(source, case.base_commit, target, python, run)


def prepare_worktree(
    source: str | Path,
    commit: str,
    target: str | Path,
    python: str | None = None,
    run: Runner = run_checked,
) -> Path:
    """Create (or recreate) a worktree of `source` at `commit` in `target`, with its own venv.

    The environment is the one the code had when it was written: a Python released well before
    the commit, and dependencies as they were on PyPI the day after it. Today's releases of a
    dependency often break years-old code that was fine at the time.
    """
    when = commit_date(source, commit)
    target = Path(target).resolve()
    git = ["git", "-C", str(source)]
    if target.exists():
        run([*git, "worktree", "remove", "--force", str(target)])
    run([*git, "worktree", "add", "--detach", "--force", str(target), commit])
    if is_node_checkout(target):
        install_node_env(target, when)
        return target
    if python is None:
        version = era_python(when)
        docker = get_settings().sandbox == "docker"
        python = standalone_python(version) if docker else version
    install_env(target, python, run, exclude_newer=(when + timedelta(days=1)).date().isoformat())
    return target


# CPython feature releases. A version is used for code written at least LAG_DAYS after it came
# out, so the libraries the code depends on have had time to support it.
PYTHON_RELEASES = [("3.9", "2020-10-05"), ("3.10", "2021-10-04"), ("3.11", "2022-10-24"),
                   ("3.12", "2023-10-02"), ("3.13", "2024-10-07")]  # fmt: skip
LAG_DAYS = 180
NEWEST_PYTHON = "3.12"


def era_python(when: datetime) -> str:
    """The newest Python (up to NEWEST_PYTHON) released LAG_DAYS or more before `when`."""
    chosen = PYTHON_RELEASES[0][0]
    for version, released in PYTHON_RELEASES:
        cutoff = datetime.fromisoformat(released).replace(tzinfo=UTC) + timedelta(days=LAG_DAYS)
        if when >= cutoff:
            chosen = version
        if version == NEWEST_PYTHON:
            break
    return chosen


def commit_date(source: str | Path, commit: str) -> datetime:
    done = subprocess.run(
        ["git", "-C", str(source), "show", "-s", "--format=%cI", commit],
        check=True,
        capture_output=True,
        text=True,
    )
    return datetime.fromisoformat(done.stdout.strip()).astimezone(UTC)


def prepare_live_checkout(
    repo: str,
    issue_number: int,
    workspace_root: str | Path,
    python: str | None = None,
    run: Runner = run_checked,
) -> Path:
    """Shallow-clone `repo`'s default branch for one live issue and install its environment."""
    if not REPO_NAME.match(repo):
        raise ValueError(f"not a repository name: {repo!r}")
    target = (Path(workspace_root) / "live" / f"{repo.replace('/', '__')}-{issue_number}").resolve()
    if target.exists():
        shutil.rmtree(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    run(["git", "clone", "--quiet", "--depth", "1", f"https://github.com/{repo}.git", str(target)])
    if is_node_checkout(target):
        install_node_env(target, None)
        return target
    if python is None:
        docker = get_settings().sandbox == "docker"
        python = standalone_python() if docker else PYTHON_VERSION
    install_env(target, python, run)
    return target


def install_checkout(target: Path) -> None:
    """Set up an existing checkout for the sandbox: Node or a standalone-Python virtualenv."""
    if is_node_checkout(target):
        install_node_env(target, None)
    else:
        install_env(target, standalone_python())


def install_env(
    target: Path, python: str, run: Runner = run_checked, exclude_newer: str | None = None
) -> None:
    """A .venv in `target` with the project (editable) and its test dependencies.

    Install plans go from most to least complete (see `install_plans`); the first that installs
    wins. Old pinned requirement files often fail on a newer Python, while the same packages
    unpinned install fine.
    """
    venv_python = target / ".venv" / "bin" / "python"
    run(["uv", "venv", "--quiet", "--python", python, str(target / ".venv")])
    plans = install_plans(target)
    if exclude_newer and exclude_newer < PKG_RESOURCES_CUTOFF:
        # Older pytest and plugins import pkg_resources, which a venv lacks without setuptools.
        plans = [(extras, [*args, OLD_SETUPTOOLS]) for extras, args in plans]
    for i, (extras, args) in enumerate(plans):
        project = f"{target}[{','.join(extras)}]" if extras else str(target)
        command = ["uv", "pip", "install", "--quiet", "--python", str(venv_python)]
        if exclude_newer:
            command += ["--exclude-newer", exclude_newer]
            # Build backends stay current: old ones cannot do editable installs (PEP 660).
            for backend in BUILD_BACKENDS:
                command += ["--exclude-newer-package", f"{backend}={FAR_FUTURE}"]
        try:
            run([*command, "-e", project, *args])
            break
        except subprocess.CalledProcessError:
            if i == len(plans) - 1:
                raise
    missing = missing_conftest_imports(target)
    if missing:
        # The plan that installed left out something the test setup imports: add it by name.
        run([*command, *(PACKAGE_FOR_MODULE.get(m, m) for m in missing)])


BUILD_BACKENDS = (
    "setuptools",
    "setuptools-scm",
    "wheel",
    "flit-core",
    "hatchling",
    "hatch-vcs",
    "poetry-core",
    "pdm-backend",
)
FAR_FUTURE = "2100-01-01"
PKG_RESOURCES_CUTOFF = "2024-01-01"
OLD_SETUPTOOLS = "setuptools<70"  # still has pkg_resources; new enough for editable installs
InstallPlan = tuple[list[str], list[str]]  # (extras of the project, other `uv pip install` args)


def install_plans(checkout: str | Path) -> list[InstallPlan]:
    """Ways to install the project's test dependencies, most complete first; pytest always."""
    root = Path(checkout)
    extras = find_test_extras(root)
    requirements = find_test_requirements(root)
    plans: list[InstallPlan] = [(extras, [*requirements, "pytest"])]
    loose = [r for r in requirements if r != "-r" and not r.startswith(str(root))]
    for name in REQUIREMENTS_FILES + REQUIREMENTS_IN:
        if (root / name).is_file() and name.endswith(".txt"):
            # The same file unpinned: package names only.
            loose += _requirement_names(root / name)
    plans.append((extras, sorted({*loose, "pytest"})))
    plans.append(([], ["pytest"]))
    unique: list[InstallPlan] = []
    for plan in plans:
        if plan not in unique:
            unique.append(plan)
    return unique


# Import names whose PyPI package has another name.
PACKAGE_FOR_MODULE = {"yaml": "pyyaml", "dateutil": "python-dateutil", "PIL": "pillow"}


def missing_conftest_imports(checkout: Path) -> list[str]:
    """Top-level modules that the checkout's conftest files import but its venv cannot."""
    names: set[str] = set()
    for conftest in (checkout / "conftest.py", checkout / "tests" / "conftest.py"):
        if not conftest.is_file():
            continue
        try:
            tree = ast.parse(conftest.read_text(encoding="utf-8"))
        except SyntaxError:
            continue
        for node in tree.body:
            if isinstance(node, ast.Import):
                names |= {a.name.split(".")[0] for a in node.names}
            elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
                names.add(node.module.split(".")[0])
    python = checkout_python(checkout)
    if not names or python is None:
        return []
    probe = (
        "import importlib.util, sys\n"
        "print(' '.join(n for n in sys.argv[1:] if importlib.util.find_spec(n) is None))"
    )
    # check=False: a failing probe just means nothing is repaired.
    done = subprocess.run(
        [str(python), "-c", probe, *sorted(names)],
        check=False,
        cwd=checkout,
        capture_output=True,
        text=True,
    )
    return done.stdout.split() if done.returncode == 0 else []


def find_test_extras(root: Path) -> list[str]:
    """Extras of the project that hold its test dependencies."""
    found: set[str] = set()
    pyproject = _pyproject(root)
    optional = pyproject.get("project", {}).get("optional-dependencies", {})
    found |= {name for name in TEST_GROUPS if name in optional}
    cfg = configparser.ConfigParser(interpolation=None)
    for name in ("setup.cfg", "tox.ini"):
        if (root / name).is_file():
            try:
                cfg.read(root / name, encoding="utf-8")
            except configparser.Error:
                continue
    if cfg.has_section("options.extras_require"):
        found |= {n for n in TEST_GROUPS if cfg.has_option("options.extras_require", n)}
    if cfg.has_option("testenv", "extras"):
        # tox substitutions such as {env:EXTRAS:tests} fall back to their default.
        raw = re.sub(r"\{env:[^:}]*:?([^}]*)\}", r"\1", cfg.get("testenv", "extras"))
        found |= {e.strip() for e in re.split(r"[,\s]+", raw) if e.strip()}
    return sorted(e for e in found if re.fullmatch(r"[A-Za-z0-9_.-]+", e))


def find_test_requirements(root: Path) -> list[str]:
    """Test dependencies declared outside the project's extras."""
    pyproject = _pyproject(root)
    groups = pyproject.get("dependency-groups", {})
    for name in (*TEST_GROUPS, "dev"):
        # A "dev" group usually holds the test plugins (pytest-cov and the like) when no test
        # group exists.
        if name in groups:
            return sorted(_group(groups, name, set()))
    poetry = pyproject.get("tool", {}).get("poetry", {})
    poetry_deps: dict[str, Any] = dict(poetry.get("dev-dependencies", {}))
    for name, group in poetry.get("group", {}).items():
        if name in (*TEST_GROUPS, "dev"):
            poetry_deps.update(group.get("dependencies", {}))
    if poetry_deps:
        return sorted(n for n in poetry_deps if n.lower() != "python")
    for name in REQUIREMENTS_IN + REQUIREMENTS_FILES:
        if (root / name).is_file():
            return ["-r", str(root / name)]
    return []


def _group(groups: dict[str, Any], name: str, seen: set[str]) -> set[str]:
    """A dependency group's requirements, following {include-group = ...} entries."""
    if name in seen or name not in groups:
        return set()
    seen.add(name)
    deps: set[str] = set()
    for item in groups[name]:
        if isinstance(item, str):
            deps.add(item)
        elif isinstance(item, dict) and "include-group" in item:
            deps |= _group(groups, str(item["include-group"]), seen)
    return deps


def _pyproject(root: Path) -> dict[str, Any]:
    path = root / "pyproject.toml"
    if not path.is_file():
        return {}
    try:
        return tomllib.loads(path.read_text(encoding="utf-8"))
    except tomllib.TOMLDecodeError:
        return {}


def _requirement_names(path: Path) -> list[str]:
    names = []
    for line in path.read_text(encoding="utf-8").splitlines():
        match = re.match(r"^\s*([A-Za-z0-9][A-Za-z0-9_.-]*)", line)
        if match and not line.lstrip().startswith(("-", "#")):
            names.append(match.group(1))
    return names


def checkout_python(checkout: str | Path) -> Path | None:
    """The checkout's own interpreter, if `prepare_checkout` created one."""
    candidate = Path(checkout) / ".venv" / "bin" / "python"
    return candidate if candidate.exists() else None


SETUP_ERROR_CHARS = 2_000


def process_output(exc: BaseException) -> str:
    """What a failed command printed: stderr, then stdout, where yarn writes its reasons
    (redux-toolkit#3778's install said only "exit status 1" until stdout was kept)."""
    parts = [str(exc)] if not isinstance(exc, subprocess.CalledProcessError) else []
    for name in ("stderr", "stdout"):
        value = getattr(exc, name, None)
        if isinstance(value, bytes):
            value = value.decode(errors="replace")
        if isinstance(value, str) and value.strip():
            parts.append(value.strip() if name == "stderr" else f"--- stdout ---\n{value.strip()}")
    return "\n".join(parts) or str(exc)


def setup_error_text(exc: BaseException, detail: str) -> str:
    """A setup error for a case's row: the end of the output, where the cause is (the start is
    usually warnings), with the start kept short."""
    text = f"{type(exc).__name__}: {detail}"
    if len(text) <= SETUP_ERROR_CHARS:
        return text
    head = text[:300]
    return f"{head}\n[...]\n{text[-(SETUP_ERROR_CHARS - len(head) - 7) :]}"
