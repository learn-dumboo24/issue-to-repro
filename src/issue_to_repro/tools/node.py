"""JavaScript and TypeScript checkouts: how to tell one apart, name its test, run it and read the result.

A checkout is a Node project when it has a package.json and no Python project files. Its tests run
with the project's own vitest or jest from node_modules, with a JSON reporter, so the outcome is
read from counts rather than from text. A suite that fails before any test runs (an import, syntax
or config error) is a broken test, never a reproduction.
"""

import json
import re
from enum import StrEnum
from pathlib import Path
from typing import Any

PYTHON_MARKERS = ("pyproject.toml", "setup.py", "setup.cfg")
TEST_NAME = re.compile(r"^issue-repro[A-Za-z0-9_-]*\.(test|spec)\.(c|m)?(j|t)sx?$")
FRAMEWORKS = ("vitest", "jest")
EXISTING_TEST = re.compile(r"\.(test|spec)\.[cm]?[jt]sx?$")


class Framework(StrEnum):
    VITEST = "vitest"
    JEST = "jest"


def is_node_checkout(root: Path) -> bool:
    return (root / "package.json").is_file() and not any(
        (root / name).exists() for name in PYTHON_MARKERS
    )


def package_json(root: Path) -> dict[str, Any]:
    try:
        data = json.loads((root / "package.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def framework(root: Path) -> Framework | None:
    """The test framework the project depends on, vitest before jest."""
    data = package_json(root)
    deps: dict[str, Any] = {}
    for key in ("devDependencies", "dependencies"):
        section = data.get(key)
        if isinstance(section, dict):
            deps.update(section)
    for name in FRAMEWORKS:
        if name in deps:
            return Framework(name)
    scripts = " ".join(str(v) for v in (data.get("scripts") or {}).values())
    for name in FRAMEWORKS:
        if re.search(rf"\b{name}\b", scripts):
            return Framework(name)
    return None


def workspace_packages(root: Path) -> list[Path]:
    """The workspace packages of a monorepo (npm or yarn `workspaces`, pnpm-workspace.yaml)."""
    patterns: list[str] = []
    workspaces = package_json(root).get("workspaces")
    if isinstance(workspaces, dict):
        workspaces = workspaces.get("packages")
    if isinstance(workspaces, list):
        patterns += [str(p) for p in workspaces]
    pnpm = root / "pnpm-workspace.yaml"
    if pnpm.is_file():
        in_packages = False
        for line in pnpm.read_text(encoding="utf-8").splitlines():
            if re.match(r"^packages\s*:", line):
                in_packages = True
                continue
            if in_packages:
                item = re.match(r"^\s+-\s*['\"]?([^'\"#]+?)['\"]?\s*(#.*)?$", line)
                if item:
                    patterns.append(item.group(1))
                elif line.strip() and not line.startswith((" ", "\t")):
                    in_packages = False
    found: list[Path] = []
    for pattern in patterns:
        if pattern.startswith("!") or ".." in Path(pattern).parts:
            continue
        for path in sorted(root.glob(pattern.rstrip("/"))):
            if (path / "package.json").is_file() and path not in found:
                found.append(path)
    return found


def project_framework(root: Path) -> Framework | None:
    """The checkout's test framework: the root package's, else the first workspace package's."""
    fw = framework(root)
    if fw:
        return fw
    for package in workspace_packages(root):
        fw = framework(package)
        if fw:
            return fw
    return None


def test_package(root: Path, target: Path) -> Path:
    """Where a test runs from: the checkout when its own package.json names a test framework
    (that root config knows the workspace), otherwise the nearest package above the test whose
    package.json does, as in a monorepo whose root only holds tooling."""
    if framework(root):
        return root
    for directory in target.parents:
        if directory == root or root not in directory.parents:
            break
        if (directory / "package.json").is_file() and framework(directory):
            return directory
    return root


def test_extension(root: Path) -> str:
    """The extension the project's own tests use (.test.ts, .spec.js, ...), the most common one
    first; `.test.ts` for TypeScript projects without tests yet, `.test.js` otherwise."""
    counts: dict[str, int] = {}
    for path in root.rglob("*"):
        if "node_modules" in path.parts or ".git" in path.parts:
            continue
        match = EXISTING_TEST.search(path.name)
        if match and path.is_file():
            counts[match.group(0)] = counts.get(match.group(0), 0) + 1
    if counts:
        return max(sorted(counts), key=lambda ext: counts[ext])
    return ".test.ts" if (root / "tsconfig.json").exists() else ".test.js"


def framework_entry(package_dir: Path, fw: Framework, root: Path | None = None) -> Path:
    """The framework's own CLI script inside node_modules (run with node, never a shell shim),
    looked up like Node does: the package's node_modules, then each parent's up to `root`."""
    root = root or package_dir
    directory = package_dir
    while True:
        package = directory / "node_modules" / fw.value
        data = package_json(package)
        bin_field = data.get("bin")
        rel: str | None = None
        if isinstance(bin_field, str):
            rel = bin_field
        elif isinstance(bin_field, dict):
            rel = bin_field.get(fw.value) or next(iter(bin_field.values()), None)
        if rel and (package / rel).is_file():
            return package / rel
        if directory == root or root not in directory.parents:
            break
        directory = directory.parent
    raise ValueError(
        f"{fw.value} is not installed in {package_dir}/node_modules; prepare the checkout"
    )


def test_arguments(fw: Framework, relpath: str) -> list[str]:
    """Arguments after `node <entry>` that run one test file and print a JSON report."""
    if fw is Framework.VITEST:
        # The project's config may send the json reporter to a file; send it to stdout instead.
        # No other flags: old vitest (0.x) rejects options it does not know.
        return ["run", relpath, "--reporter=json", "--outputFile=/dev/stdout"]
    return [
        "--ci",
        "--json",
        "--runTestsByPath",
        relpath,
        "--watchman=false",
        "--cacheDirectory=/tmp/issue-repro-jest-cache",
        "--colors=false",
    ]


def find_report(output: str) -> dict[str, Any] | None:
    """The last JSON test report (vitest's json reporter, jest --json) in the output."""
    for match in reversed(list(re.finditer(r'\{\s*"num(Failed|Total|Passed)', output))):
        try:
            report, _ = json.JSONDecoder().raw_decode(output[match.start() :])
        except ValueError:
            continue
        if isinstance(report, dict) and "numTotalTests" in report:
            return report
    return None


def _counted(test: dict[str, Any]) -> bool:
    """Whether a result counts. Vitest's typecheck mode (on in some projects' configs) adds a
    type-only twin of every test that passes whenever the file compiles, so a passing twin says
    nothing about the bug. A failing one is a real type error and still counts."""
    meta = test.get("meta") or {}
    return not (meta.get("typecheck") and test.get("status") == "passed")


def _tally(report: dict[str, Any]) -> tuple[int, int, int]:
    """(total, failed, passed) over the results that count."""
    tests = [
        t
        for suite in report.get("testResults") or []
        for t in suite.get("assertionResults") or []
        if _counted(t)
    ]
    if not tests and not any(s.get("assertionResults") for s in report.get("testResults") or []):
        return (
            int(report.get("numTotalTests") or 0),
            int(report.get("numFailedTests") or 0),
            int(report.get("numPassedTests") or 0),
        )
    failed = sum(t.get("status") == "failed" for t in tests)
    passed = sum(t.get("status") == "passed" for t in tests)
    return len(tests), failed, passed


def classify(returncode: int, output: str) -> str:
    """One run's outcome, as sandbox.RunOutcome values: failed, passed, invalid, partial, error."""
    report = find_report(output)
    if report is None:
        return "error" if returncode else "invalid"
    suites = report.get("testResults") or []
    load_failed = any(
        s.get("status") == "failed" and not (s.get("assertionResults") or []) for s in suites
    )
    total, failed, passed = _tally(report)
    if load_failed or total == 0:
        return "invalid"
    if failed and passed:
        return "partial"
    if failed:
        return "failed"
    if returncode and not (report.get("success") is True and _typecheck_mode(report)):
        return "error"
    # In typecheck mode vitest exits 1 for a type checker error outside the test (a deprecated
    # tsconfig option, say) while every test passed and the report says success.
    return "passed"


def _typecheck_mode(report: dict[str, Any]) -> bool:
    return any(
        (t.get("meta") or {}).get("typecheck")
        for suite in report.get("testResults") or []
        for t in suite.get("assertionResults") or []
    )


def failure_summary(output: str, limit: int = 4_000) -> str:
    """The failure messages from the report, which is what the agents need to read."""
    report = find_report(output)
    if report is None:
        return output[-limit:]
    lines: list[str] = []
    for suite in report.get("testResults") or []:
        if suite.get("message"):
            lines.append(str(suite["message"]))
        for test in suite.get("assertionResults") or []:
            if not _counted(test):
                continue
            name = test.get("fullName") or test.get("title") or "test"
            lines.append(f"{test.get('status', '?')}: {name}")
            lines.extend(str(m) for m in test.get("failureMessages") or [])
    total, failed, passed = _tally(report)
    counts = f"{failed} failed, {passed} passed, {total} total"
    return ("\n".join(lines) + "\n" + counts)[-limit:]


def setup_note(root: Path) -> str:
    """One line for the agents: the project's test runner and how to name the test file."""
    fw = project_framework(root)
    runner = fw.value if fw else "an unknown test runner"
    return (
        f"This is a JavaScript/TypeScript project tested with {runner}. Name the test file "
        f"issue-repro-<issue number>{test_extension(root)} and put it where the project keeps "
        "its tests, so the runner's configuration picks it up."
    )
