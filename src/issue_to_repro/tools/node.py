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


def framework_entry(root: Path, fw: Framework) -> Path:
    """The framework's own CLI script inside node_modules (run with node, never a shell shim)."""
    package = root / "node_modules" / fw.value
    data = package_json(package)
    bin_field = data.get("bin")
    rel: str | None = None
    if isinstance(bin_field, str):
        rel = bin_field
    elif isinstance(bin_field, dict):
        rel = bin_field.get(fw.value) or next(iter(bin_field.values()), None)
    if not rel or not (package / rel).is_file():
        raise ValueError(
            f"{fw.value} is not installed in {root}/node_modules; prepare the checkout"
        )
    return package / rel


def test_arguments(fw: Framework, relpath: str) -> list[str]:
    """Arguments after `node <entry>` that run one test file and print a JSON report."""
    if fw is Framework.VITEST:
        return ["run", relpath, "--reporter=json", "--no-color", "--watch=false"]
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
    for match in reversed(list(re.finditer(r'\{"num(Failed|Total|Passed)', output))):
        try:
            report, _ = json.JSONDecoder().raw_decode(output[match.start() :])
        except ValueError:
            continue
        if isinstance(report, dict) and "numTotalTests" in report:
            return report
    return None


def classify(returncode: int, output: str) -> str:
    """One run's outcome, as sandbox.RunOutcome values: failed, passed, invalid, partial, error."""
    report = find_report(output)
    if report is None:
        return "error" if returncode else "invalid"
    suites = report.get("testResults") or []
    load_failed = any(
        s.get("status") == "failed" and not (s.get("assertionResults") or []) for s in suites
    )
    total = int(report.get("numTotalTests") or 0)
    failed = int(report.get("numFailedTests") or 0)
    passed = int(report.get("numPassedTests") or 0)
    if load_failed or total == 0:
        return "invalid"
    if failed and passed:
        return "partial"
    if failed:
        return "failed"
    return "passed" if returncode == 0 else "error"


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
            name = test.get("fullName") or test.get("title") or "test"
            lines.append(f"{test.get('status', '?')}: {name}")
            lines.extend(str(m) for m in test.get("failureMessages") or [])
    counts = (
        f"{report.get('numFailedTests', 0)} failed, {report.get('numPassedTests', 0)} passed, "
        f"{report.get('numTotalTests', 0)} total"
    )
    return ("\n".join(lines) + "\n" + counts)[-limit:]


def setup_note(root: Path) -> str:
    """One line for the agents: the project's test runner and how to name the test file."""
    fw = framework(root)
    runner = fw.value if fw else "an unknown test runner"
    return (
        f"This is a JavaScript/TypeScript project tested with {runner}. Name the test file "
        f"issue-repro-<issue number>{test_extension(root)} and put it where the project keeps "
        "its tests, so the runner's configuration picks it up."
    )
