"""JavaScript and TypeScript checkouts: how to tell one apart, name its test, run it and read the result.

A checkout is a Node project when it has a package.json and no Python project files. Its tests run
with the project's own vitest or jest from node_modules, with a JSON reporter, so the outcome is
read from counts rather than from text. A suite that fails before any test runs (an import, syntax
or config error) is a broken test, never a reproduction.
"""

import json
import re
import zoneinfo
from dataclasses import dataclass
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


def _dependencies(data: dict[str, Any]) -> dict[str, Any]:
    deps: dict[str, Any] = {}
    for key in ("devDependencies", "dependencies"):
        section = data.get(key)
        if isinstance(section, dict):
            deps.update(section)
    return deps


# How the project's own `test` script runs its tests. A project that has both vitest and jest
# installed runs one of them in `npm test`, often with a config file of its own; a test run any
# other way can pass where the project's command crashes, or the other way round.
SCRIPT_CALL = re.compile(
    r"\b(?:npm|pnpm)\s+(?:run(?:-script)?\s+)?['\"]?([\w:.\-/]+)|\byarn\s+(?:run\s+)?['\"]?([\w:.\-/]+)"
)
FRAMEWORK_CALL = re.compile(r"(?:^|[\s/(])(vitest|jest)(?=[\s)'\"]|$)")
CONFIG_FLAG = re.compile(r"(?:--config(?:=|\s+)|(?:^|\s)-c\s+)(['\"]?)([^\s'\"]+)\1")
SCRIPT_SEPARATOR = re.compile(r"&&|\|\||;")
MAX_SCRIPTS = 8


@dataclass(frozen=True)
class TestCommand:
    framework: Framework
    config: str | None = None
    segment: str = ""


def test_script_chain(package_dir: Path) -> list[str]:
    """The `test` script and the scripts it runs (`npm run x`, `yarn x`), in the order called."""
    scripts = package_json(package_dir).get("scripts")
    if not isinstance(scripts, dict):
        return []
    chain: list[str] = []
    queue, seen = ["test"], set()
    while queue and len(chain) < MAX_SCRIPTS:
        name = queue.pop(0)
        command = scripts.get(name)
        if name in seen or not isinstance(command, str):
            continue
        seen.add(name)
        chain.append(command)
        for match in SCRIPT_CALL.finditer(command):
            ref = match.group(1) or match.group(2)
            if ref in scripts:
                queue.append(ref)
    return chain


def script_command(package_dir: Path) -> TestCommand | None:
    """The framework (and its --config file) that the project's `test` script runs first."""
    for command in test_script_chain(package_dir):
        for segment in SCRIPT_SEPARATOR.split(command):
            call = FRAMEWORK_CALL.search(segment)
            if not call:
                continue
            flag = CONFIG_FLAG.search(segment[call.end() :])
            config = flag.group(2) if flag and (package_dir / flag.group(2)).is_file() else None
            return TestCommand(Framework(call.group(1)), config, segment.strip())
    return None


# Node's own flags in the project's test command: `node --experimental-vm-modules ...` (also as
# `yarn node`) or NODE_OPTIONS='...'. Only flags of this shape are passed on.
NODE_CALL_FLAGS = re.compile(r"\bnode((?:\s+--[a-z][\w-]*(?:=[\w.:/@-]+)?)+)")
NODE_OPTIONS_SETTING = re.compile(r"""\bNODE_OPTIONS\s*=\s*(['"]?)([^'"&|;]+)\1""")
NODE_FLAG = re.compile(r"--[a-z][\w-]*(?:=[\w.:/@-]+)?")


def node_flags(package_dir: Path) -> list[str]:
    """The Node flags the project's `test` script starts its runner with (jotai#1812 needs
    --experimental-vm-modules for jest to load ESM)."""
    flags: list[str] = []
    for command in test_script_chain(package_dir):
        found = [m.group(1) for m in NODE_CALL_FLAGS.finditer(command)]
        found += [m.group(2) for m in NODE_OPTIONS_SETTING.finditer(command)]
        for text in found:
            for flag in text.split():
                if NODE_FLAG.fullmatch(flag) and flag not in flags:
                    flags.append(flag)
    return flags


def framework(root: Path) -> Framework | None:
    """The test framework the project runs: the one its `test` script calls when that one is
    installed, otherwise the one it depends on, vitest before jest."""
    data = package_json(root)
    deps = _dependencies(data)
    command = script_command(root)
    if command and command.framework.value in deps:
        return command.framework
    for name in FRAMEWORKS:
        if name in deps:
            return Framework(name)
    scripts = " ".join(str(v) for v in (data.get("scripts") or {}).values())
    for name in FRAMEWORKS:
        if re.search(rf"\b{name}\b", scripts):
            return Framework(name)
    return None


def test_config(package_dir: Path, fw: Framework) -> str | None:
    """The config file the project's `test` script passes to `fw`, if any."""
    command = script_command(package_dir)
    return command.config if command and command.framework is fw else None


# Time zones. A date or time test can pass in one system time zone and fail in another, so it
# runs in the zone the project's own test command sets and again in another zone.
TZ_SETTING = re.compile(r"""\bTZ\s*[=:]\s*["']?([A-Za-z]+(?:/[A-Za-z0-9_+\-]+)*)""")
ZONE_FILES = (
    "scripts/*",
    "Dockerfile",
    "docker/Dockerfile",
    ".github/workflows/*.yml",
    ".github/workflows/*.yaml",
    "jest.config.*",
    "vitest.config.*",
)
SECOND_ZONES = ("America/New_York", "UTC")
MAX_EXTRA_ZONES = 2
MAX_ZONE_FILE_BYTES = 200_000
TIME_TEST = re.compile(
    r"\bnew Date\b|\bDate\.(?:now|UTC|parse)\b|getTimezoneOffset|time ?zone|\bTZ\b|toISO|"
    r"\btoLocale\w*String\b|Intl\.DateTimeFormat|\bTemporal\b|\bdayjs\b|\bluxon\b|\bmoment\b|"
    r"date-fns",
    re.IGNORECASE,
)


def _zones_in(text: str) -> list[str]:
    zones: list[str] = []
    for match in TZ_SETTING.finditer(text):
        zone = match.group(1)
        try:
            zoneinfo.ZoneInfo(zone)
        except (zoneinfo.ZoneInfoNotFoundError, ValueError):
            continue
        if zone not in zones:
            zones.append(zone)
    return zones


def project_time_zones(root: Path) -> list[str]:
    """Every system time zone the project's scripts, CI or Docker setup run tests in."""
    texts = test_script_chain(root)
    scripts = package_json(root).get("scripts")
    if isinstance(scripts, dict):
        texts += [str(v) for v in scripts.values()]
    for pattern in ZONE_FILES:
        for path in sorted(root.glob(pattern)):
            try:
                if path.is_file() and path.stat().st_size <= MAX_ZONE_FILE_BYTES:
                    texts.append(path.read_text(encoding="utf-8"))
            except (OSError, UnicodeDecodeError):
                continue
    zones: list[str] = []
    for text in texts:
        zones += [z for z in _zones_in(text) if z not in zones]
    return zones


def project_zone(root: Path) -> str | None:
    """The time zone the project's own test command runs in: the one set on the command that
    calls the framework; else, when the test script sets none at all, the one its other scripts,
    CI or Docker setup use; None for the system's own zone."""
    command = script_command(root)
    if command:
        zones = _zones_in(command.segment)
        if zones:
            return zones[0]
    if any(_zones_in(text) for text in test_script_chain(root)):
        return None  # the script sets zones only for some of its runs, not the main one
    zones = project_time_zones(root)
    return zones[0] if zones else None


def extra_zones(root: Path, main: str | None) -> list[str]:
    """The other time zones a time-related test is also run in: the project's own first, then
    a second zone such as America/New_York."""
    effective = main or "UTC"
    zones: list[str] = []
    for zone in [*project_time_zones(root), *SECOND_ZONES]:
        if zone != effective and zone not in zones:
            zones.append(zone)
    return zones[:MAX_EXTRA_ZONES]


def is_time_test(root: Path, code: str) -> bool:
    """Whether a test can depend on the system time zone: it uses dates or times, or the
    project runs its tests in a set zone."""
    return bool(TIME_TEST.search(code)) or bool(project_time_zones(root))


# A test file that imports another runner's API crashes under the project's own command.
VITEST_IMPORT = re.compile(r"""from\s+['"]vitest['"]|require\(\s*['"]vitest['"]\s*\)""")


def wrong_runner_note(fw: Framework, code: str) -> str | None:
    """Why a test written for another runner cannot run under the project's command, or None."""
    if fw is Framework.JEST and VITEST_IMPORT.search(code):
        return (
            "This project's own test command runs jest, but the test imports from 'vitest', so it "
            "crashes there. Import test and expect from '@jest/globals' (or use the globals) as "
            "the project's existing tests do."
        )
    return None


def entry_needs_build(package: Path) -> bool:
    """Whether the package's own entry file (main or module) is missing and a build script
    would make it. Install scripts are off, so such a package only loads by its name after the
    build, which then runs in the sandbox with the test."""
    data = package_json(package)
    scripts = data.get("scripts")
    if not isinstance(scripts, dict) or "build" not in scripts:
        return False
    entries = [data[k] for k in ("main", "module") if isinstance(data.get(k), str)]
    return any(not (package / e).exists() and not (package / f"{e}.js").exists() for e in entries)


def workspace_dependencies(root: Path, package: Path) -> list[Path]:
    """Workspace packages that `package` depends on, directly or through each other;
    dependencies first."""
    named: dict[str, Path] = {}
    for member in workspace_packages(root):
        name = package_json(member).get("name")
        if isinstance(name, str):
            named[name] = member
    order: list[Path] = []
    seen: set[Path] = set()

    def visit(current: Path) -> None:
        if current in seen:
            return
        seen.add(current)
        data = package_json(current)
        for dep in sorted({**_dependencies(data), **(data.get("peerDependencies") or {})}):
            member = named.get(dep)
            if member is not None and member != package:
                visit(member)
        if current != package:
            order.append(current)

    visit(package)
    return order


def sibling_builds(root: Path, package: Path) -> list[Path]:
    """Workspace packages that `package` depends on whose entry is missing until they are built;
    dependencies first. TanStack Form's React tests load @tanstack/form-core by name, which
    exists only after its build."""
    return [p for p in workspace_dependencies(root, package) if entry_needs_build(p)]


# Written in a workspace package after the sandbox built it in place (the local sandbox; the
# Docker one builds in a fresh copy every run). A source file newer than it means the build is
# stale: a trial fix or the real fix changed the package after it was built (TanStack/form#523).
BUILT_MARKER = ".issue-repro-built"
BUILD_OUTPUTS = ("dist", "build", "lib", "node_modules", "coverage")


def stale_builds(root: Path, package: Path) -> list[Path]:
    """Workspace packages that `package` depends on, built by the sandbox before, whose files
    changed since; dependencies first."""
    stale = []
    for member in workspace_dependencies(root, package):
        marker = member / BUILT_MARKER
        if not marker.is_file():
            continue
        built = marker.stat().st_mtime
        if any(
            path.is_file() and path.stat().st_mtime > built
            for path in member.rglob("*")
            if path != marker and not set(path.relative_to(member).parts[:1]) & set(BUILD_OUTPUTS)
        ):
            stale.append(member)
    return stale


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
        owner = owning_package(root, target)
        if owner != root and _runs_tests_itself(owner) and not _runs_tests_itself(root):
            return owner
        return root
    for directory in target.parents:
        if directory == root or root not in directory.parents:
            break
        if (directory / "package.json").is_file() and framework(directory):
            return directory
    return root


# Files that configure a package's own test run. A vite.config counts only with a `test` block.
VITEST_CONFIGS = ("vitest.config", "vitest.workspace", "vitest.projects")
JEST_CONFIGS = ("jest.config",)
CONFIG_SUFFIXES = (".ts", ".mts", ".cts", ".js", ".mjs", ".cjs", ".json")
VITE_TEST_BLOCK = re.compile(r"\btest\s*:\s*\{")


def _runs_tests_itself(package: Path) -> bool:
    """Whether a package configures or calls its test framework itself: a test script that calls
    it, a vitest or jest config file, a vite.config with a `test` block, or a `jest` key. TanStack
    Form's root only depends on vitest and runs each package's tests through nx, so a test in
    packages/react-form has to run from there, with its jsdom environment and setup file."""
    if script_command(package) is not None or "jest" in package_json(package):
        return True
    for stem in (*VITEST_CONFIGS, *JEST_CONFIGS):
        if any((package / f"{stem}{suffix}").is_file() for suffix in CONFIG_SUFFIXES):
            return True
    for suffix in CONFIG_SUFFIXES:
        vite = package / f"vite.config{suffix}"
        if vite.is_file():
            try:
                if VITE_TEST_BLOCK.search(vite.read_text(encoding="utf-8")):
                    return True
            except (OSError, UnicodeDecodeError):
                continue
    return False


def owning_package(root: Path, target: Path) -> Path:
    """The package a test file sits in: the nearest folder above it with a package.json, up to the
    checkout. In TanStack Form the root config runs packages/react-form's tests, but it is
    react-form that depends on the unbuilt @tanstack/form-core."""
    for directory in target.parents:
        if directory == root or root not in directory.parents:
            break
        if (directory / "package.json").is_file():
            return directory
    return root


def _extension_counts(root: Path) -> dict[str, int]:
    counts: dict[str, int] = {}
    for path in root.rglob("*"):
        if "node_modules" in path.parts or ".git" in path.parts:
            continue
        match = EXISTING_TEST.search(path.name)
        if match and path.is_file():
            counts[match.group(0)] = counts.get(match.group(0), 0) + 1
    return counts


def test_extension(root: Path) -> str:
    """The extension the project's own tests use (.test.ts, .spec.js, ...), the most common one
    first; `.test.ts` for TypeScript projects without tests yet, `.test.js` otherwise."""
    counts = _extension_counts(root)
    if counts:
        return max(sorted(counts), key=lambda ext: counts[ext])
    return ".test.ts" if (root / "tsconfig.json").exists() else ".test.js"


def component_extension(root: Path) -> str | None:
    """The extension of the project's component tests (.test.tsx, .spec.jsx), when the most
    common one has no JSX: React Hook Form's tests are mostly .test.ts, but its component tests
    are .test.tsx, and 11 of run 12's 39 tests built pages from nested createElement calls."""
    counts = _extension_counts(root)
    main = test_extension(root)
    if main.endswith("x"):
        return None
    jsx = {ext: n for ext, n in counts.items() if ext.endswith("x")}
    return max(sorted(jsx), key=lambda ext: jsx[ext]) if jsx else None


def bin_script(
    package_dir: Path, name: str, root: Path | None = None, command: str | None = None
) -> Path | None:
    """A package's CLI script (`command`, by default the package's name) inside node_modules, run
    with node, never a shell shim, and looked up like Node does: the package's node_modules, then
    each parent's up to `root`."""
    root = root or package_dir
    directory = package_dir
    while True:
        package = directory / "node_modules" / name
        data = package_json(package)
        bin_field = data.get("bin")
        rel: str | None = None
        if isinstance(bin_field, str):
            rel = bin_field
        elif isinstance(bin_field, dict):
            rel = bin_field.get(command or name) or next(iter(bin_field.values()), None)
        if rel and (package / rel).is_file():
            return package / rel
        if directory == root or root not in directory.parents:
            return None
        directory = directory.parent


def framework_entry(package_dir: Path, fw: Framework, root: Path | None = None) -> Path:
    """The framework's CLI script (see bin_script)."""
    entry = bin_script(package_dir, fw.value, root)
    if entry is None:
        raise ValueError(
            f"{fw.value} is not installed in {package_dir}/node_modules; prepare the checkout"
        )
    return entry


# Type-level tests. A runtime test runner does not check types: vitest's expectTypeOf and
# assertType are no-ops at runtime, and its own typecheck mode can report a file as passing while
# tsc finds errors in it. So a test file with type assertions is also checked with the project's
# tsc, and a type error inside the test file counts as a failure.
TYPE_ASSERTION = re.compile(
    r"\bexpectTypeOf\b|\bassertType\b|@ts-expect-error|\bexpectType\b|@ts-check\b"
)
TSCONFIG_NAMES = ("tsconfig.test.json", "tsconfig.spec.json", "tsconfig.json")
TYPE_CHECK_CONFIG = ".issue-repro-tsconfig.json"
# Unused locals or parameters are style errors under strict configs, not the bug.
UNUSED_CODES = frozenset({"TS6133", "TS6138", "TS6192", "TS6196", "TS6198", "TS6205"})
TSC_ERROR = re.compile(
    r"^(?P<path>.+?)\((?P<line>\d+),(?P<col>\d+)\): error (?P<code>TS\d+): (?P<msg>.*)$"
)


def is_type_test(text: str) -> bool:
    return bool(TYPE_ASSERTION.search(text))


def tsconfig_for(root: Path, target: Path) -> Path | None:
    """The nearest tsconfig above the test file, preferring a test-specific one at each level."""
    directory = target.parent
    while True:
        for name in TSCONFIG_NAMES:
            if (directory / name).is_file():
                return directory / name
        if directory == root or root not in directory.parents:
            return None
        directory = directory.parent


def type_check_config(base: Path, target: Path) -> dict[str, Any]:
    """A tsconfig that checks only the test file (and what it imports) with the project's
    settings, without emitting and without failing on unused names."""
    return {
        "extends": f"./{base.name}",
        "files": [str(target.relative_to(base.parent))],
        "include": [],
        "compilerOptions": {
            "noEmit": True,
            "composite": False,
            "incremental": False,
            "noUnusedLocals": False,
            "noUnusedParameters": False,
        },
    }


def type_errors(output: str, cwd: Path, target: Path) -> list[str]:
    """tsc's errors located in the test file, as `line:col TSxxxx message`."""
    errors = []
    for line in output.splitlines():
        match = TSC_ERROR.match(line.strip())
        if not match or match["code"] in UNUSED_CODES:
            continue
        if (cwd / match["path"]).resolve() != target.resolve():
            continue
        errors.append(f"{match['line']}:{match['col']} {match['code']} {match['msg']}")
    return errors


def test_arguments(fw: Framework, relpath: str, config: str | None = None) -> list[str]:
    """Arguments after `node <entry>` that run one test file and print a JSON report, with the
    config file the project's own test command uses."""
    chosen = ["--config", config] if config else []
    if fw is Framework.VITEST:
        # The project's config may send the json reporter to a file; send it to stdout instead.
        # No other flags: old vitest (0.x) rejects options it does not know.
        return ["run", relpath, *chosen, "--reporter=json", "--outputFile=/dev/stdout"]
    return [
        *chosen,
        "--ci",
        "--json",
        "--runTestsByPath",
        relpath,
        "--watchman=false",
        # No cache: ts-jest does not check a cached file again, so a run after the fix could
        # reuse what a run before it compiled (zod#1246).
        "--no-cache",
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


def _counted(test: dict[str, Any], type_failures: frozenset[str] = frozenset()) -> bool:
    """Whether a result counts. Vitest's typecheck mode (on in some projects' configs) adds a
    type-only twin of every test that passes whenever the file compiles, so a passing twin says
    nothing about the bug. A failing one is a real type error and still counts, and then the
    runtime twin's pass does not: a type-level test passes at runtime by design (zod#5678)."""
    meta = test.get("meta") or {}
    if meta.get("typecheck"):
        return test.get("status") != "passed"
    return not (test.get("status") == "passed" and test.get("title") in type_failures)


def _type_failures(report: dict[str, Any]) -> frozenset[str]:
    """Titles of tests whose typecheck twin failed."""
    return frozenset(
        str(t.get("title"))
        for suite in report.get("testResults") or []
        for t in suite.get("assertionResults") or []
        if (t.get("meta") or {}).get("typecheck") and t.get("status") == "failed" and t.get("title")
    )


def _tally(report: dict[str, Any]) -> tuple[int, int, int]:
    """(total, failed, passed) over the results that count."""
    failures = _type_failures(report)
    tests = [
        t
        for suite in report.get("testResults") or []
        for t in suite.get("assertionResults") or []
        if _counted(t, failures)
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


ANSI_ESCAPE = re.compile(r"\x1b\[[0-9;]*m")
TS_JEST_ERROR = re.compile(r"^(?P<path>\S+?):(?P<line>\d+):(?P<col>\d+) - error (?P<code>TS\d+): ")
# Errors in how the test is written, never the bug: a module that does not exist (TS2307), and a
# name the test uses but never declares, such as jest's `expect` without its types (TS2304,
# TS2582, TS2593; seen on jotai#1812's checkout).
NOT_THE_BUG_CODES = frozenset({"TS2307", "TS2304", "TS2582", "TS2593"})


def _type_error_load(suite: dict[str, Any]) -> bool:
    """Whether a suite failed to load only because ts-jest found type errors in the test file
    itself. ts-jest type-checks a test before running it, so a type-level test fails this way
    (immer#839); a wrong import or a syntax error is not a reproduction. Newer ts-jest heads the
    errors with "TypeScript diagnostics"; older versions print them alone (zod#1406)."""
    message = ANSI_ESCAPE.sub("", str(suite.get("message") or ""))
    test_file = str(suite.get("name") or "")
    errors = [m for line in message.splitlines() if (m := TS_JEST_ERROR.match(line.strip()))]
    return bool(errors) and all(
        test_file.endswith("/" + m["path"].lstrip("./"))
        and m["code"] not in NOT_THE_BUG_CODES
        and not m["code"].startswith("TS1")
        for m in errors
    )


def classify(returncode: int, output: str) -> str:
    """One run's outcome, as sandbox.RunOutcome values: failed, passed, invalid, partial, error."""
    report = find_report(output)
    if report is None:
        return "error" if returncode else "invalid"
    suites = report.get("testResults") or []
    not_loaded = [
        s for s in suites if s.get("status") == "failed" and not (s.get("assertionResults") or [])
    ]
    if not_loaded and len(not_loaded) == len(suites) and all(map(_type_error_load, not_loaded)):
        return "failed"
    load_failed = bool(not_loaded)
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
    failures = _type_failures(report)
    for suite in report.get("testResults") or []:
        if suite.get("message"):
            lines.append(str(suite["message"]))
        for test in suite.get("assertionResults") or []:
            if not _counted(test, failures):
                continue
            name = test.get("fullName") or test.get("title") or "test"
            lines.append(f"{test.get('status', '?')}: {name}")
            lines.extend(str(m) for m in test.get("failureMessages") or [])
    total, failed, passed = _tally(report)
    counts = f"{failed} failed, {passed} passed, {total} total"
    return ("\n".join(lines) + "\n" + counts)[-limit:]


IMPORT_LINE = re.compile(r"^\s*(import\b|\}?\s*from\s+['\"]|.*\brequire\(['\"])")
MAX_HEADER_LINES = 15


def existing_tests(root: Path) -> list[Path]:
    """The project's own test files, outside node_modules and the tool's own tests."""
    found = []
    for path in root.rglob("*"):
        if {"node_modules", ".git"} & set(path.parts):
            continue
        in_tests_dir = (
            {"__tests__", "test", "tests"} & set(path.parts[len(root.parts) : -1])
            and not any("fixture" in part for part in path.parts)
            and re.search(r"\.[cm]?[jt]sx?$", path.name)
            and not path.name.endswith(".d.ts")
        )
        if not (EXISTING_TEST.search(path.name) or in_tests_dir):
            continue
        if not TEST_NAME.match(path.name) and path.is_file():
            found.append(path)
    return sorted(found)


def example_test(root: Path, issue_text: str) -> tuple[str, str] | None:
    """An existing test to copy conventions from, and its import lines: the test whose file name
    shares the most words with the issue, else the first. It saves the reproducer a search."""
    tests = existing_tests(root)
    if not tests:
        return None
    text = issue_text.lower()

    def score(path: Path) -> int:
        """How many words of the file name appear in the issue (stringifyQuery has query)."""
        stem = path.name.split(".")[0]
        parts = {p.lower() for p in re.split(r"[^A-Za-z0-9]+|(?<=[a-z])(?=[A-Z])", stem)}
        return sum(1 for part in parts if len(part) >= 3 and part in text)

    best = max(tests, key=score)
    try:
        lines = best.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeDecodeError):
        return None
    head = lines[:40]
    last = max((i for i, line in enumerate(head) if IMPORT_LINE.match(line)), default=-1)
    if last < 0:
        return None
    header = head[: last + 1][:MAX_HEADER_LINES]
    return str(best.relative_to(root)), "\n".join(header)


def config_notes(root: Path) -> list[str]:
    """Facts from the vitest config that change how a test is written."""
    text = ""
    for config in sorted(root.glob("vitest.*")) + sorted(root.glob("vite.config.*")):
        try:
            text += config.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
    notes = []
    if re.search(r"\bglobals\s*:\s*true", text):
        notes.append("describe, it and expect are globals, so no import is needed.")
    return notes


def setup_note(root: Path, issue_text: str = "") -> str:
    """The agents' setup lines: the project's test runner, how to name the test file, and an
    existing test's imports to copy, so the reproducer need not search for its conventions."""
    fw = project_framework(root)
    runner = fw.value if fw else "an unknown test runner"
    note = (
        f"This is a JavaScript/TypeScript project tested with {runner}. Name the test file "
        f"issue-repro-<issue number>{test_extension(root)} and put it where the project keeps "
        "its tests, so the runner's configuration picks it up."
    )
    component = component_extension(root)
    if component:
        note += (
            f" Its tests that render components end in {component}: name such a test "
            f"issue-repro-<issue number>{component} and write the page in JSX, as they do."
        )
    notes = config_notes(root)
    command = script_command(root)
    if command:
        notes.append(f"The project's own test command is `{command.segment}`, and runs use it.")
    zone = project_zone(root)
    if zone:
        notes.append(f"Its tests run in the system time zone {zone}.")
    notes.append(
        "A test that uses dates or times is also run in another system time zone and must give "
        "the same result there: do not set process.env.TZ inside the test (it does not change "
        "the zone once the runtime has started); pass a zone through the library's own API, or "
        "mock Date.prototype.getTimezoneOffset."
    )
    if bin_script(root, "typescript", root, "tsc"):
        notes.append(
            "Type assertions (expectTypeOf, assertType, // @ts-expect-error) are checked: the run "
            "also type-checks the test file with the project's tsc, and a type error in it fails "
            "the test."
        )
    if notes:
        note += " " + " ".join(notes)
    example = example_test(root, issue_text)
    if example:
        path, header = example
        note += (
            f" An existing test, {path}, imports the code under test like this; use the same "
            f"import paths relative to where you put your file:\n```\n{header}\n```"
        )
    return note


# Frameworks whose CI matrix can run a project's tests on older majors than the installed one
# (jotai tests on React 16 and 17 as well as 18).
CI_FRAMEWORKS = ("react", "vue", "svelte", "preact", "solid-js")
CI_WORKFLOWS = (".github/workflows/*.yml", ".github/workflows/*.yaml")


def _ci_majors(text: str, lib: str) -> set[int]:
    name = re.escape(lib)
    majors: set[int] = set()
    for match in re.finditer(rf"(?<![\w@/-]){name}@[~^]?(\d+)\.", text):
        majors.add(int(match.group(1)))
    for match in re.finditer(rf"(?<![\w-]){name}\s*:\s*\[([^\]]*)\]", text):
        majors |= {int(m) for m in re.findall(r"(?<![\w.])(\d+)(?:\.\d+)*", match.group(1))}
    for match in re.finditer(rf"(?<![\w-]){name}\s*:\s*['\"]?(\d+)\.[\d.]*", text):
        majors.add(int(match.group(1)))
    for match in re.finditer(
        rf"(?<![\w-]){name}\s*:\s*\n((?:[ \t]*-[ \t]*['\"]?\d[\d.]*['\"]?[ \t]*\n)+)", text
    ):
        majors |= {int(m) for m in re.findall(r"-\s*['\"]?(\d+)", match.group(1))}
    return majors


def older_ci_versions(root: Path) -> dict[str, list[int]]:
    """Framework majors the project's CI also tests with that are older than the installed one,
    e.g. {"react": [16, 17]} for jotai on React 18. A test that relies on what only the newer
    major does can fail there even with the right fix (jotai#1668)."""
    texts = []
    for pattern in CI_WORKFLOWS:
        for path in sorted(root.glob(pattern)):
            try:
                if path.is_file() and path.stat().st_size <= MAX_ZONE_FILE_BYTES:
                    texts.append(path.read_text(encoding="utf-8"))
            except (OSError, UnicodeDecodeError):
                continue
    if not texts:
        return {}
    text = "\n".join(texts)
    older: dict[str, list[int]] = {}
    for lib in CI_FRAMEWORKS:
        installed = package_json(root / "node_modules" / lib).get("version")
        if not isinstance(installed, str) or not re.match(r"\d+", installed):
            continue
        current = int(re.match(r"\d+", installed).group(0))  # type: ignore[union-attr]
        found = sorted(m for m in _ci_majors(text, lib) if m < current)
        if found:
            older[lib] = found
    return older


# The older React the CI covers is installed beside the checkout's own packages, so a test can
# also run on it (see isolation.NODE_RUN_SCRIPT's OVERRIDE). React 16 is left out: jotai's CI
# patches the sources (classic JSX runtime) before it runs there.
OLDER_DIR = ".issue-repro-older"
OLDEST_RUNNABLE = {"react": 17}
# Testing Library for React 13 and later needs React 18; 12 is the last for React 16 and 17.
LEGACY_TESTING_LIBRARY = "@testing-library/react@12"


@dataclass(frozen=True)
class OlderVersion:
    """An older framework major the project's CI also runs, installed in `path`."""

    library: str
    major: int
    path: Path
    packages: tuple[str, ...]  # the names that replace the checkout's own copies

    @property
    def label(self) -> str:
        return f"{self.library.capitalize()} {self.major}"


def older_target(root: Path) -> tuple[str, int] | None:
    """The oldest framework major the CI covers that the tests can run on unchanged: React 17
    for jotai, whose CI also runs 16 and 17 while the checkout has 18."""
    for lib, oldest in OLDEST_RUNNABLE.items():
        majors = [m for m in older_ci_versions(root).get(lib, []) if m >= oldest]
        if majors:
            return lib, min(majors)
    return None


def older_specs(root: Path, lib: str, major: int) -> list[str]:
    """What to install for `lib`'s older `major`: the library, its DOM renderer when the checkout
    has one, and the last Testing Library that supports that major."""
    specs = [f"{lib}@{major}"]
    if lib == "react":
        if (root / "node_modules" / "react-dom").is_dir():
            specs.append(f"react-dom@{major}")
        testing = package_json(root / "node_modules" / "@testing-library" / "react").get("version")
        if isinstance(testing, str) and major < 18 and int(testing.split(".")[0] or 0) >= 13:
            specs.append(LEGACY_TESTING_LIBRARY)
    return specs


def older_version(root: Path) -> OlderVersion | None:
    """The older framework installed beside the checkout at setup, if any."""
    target = older_target(root)
    if target is None:
        return None
    lib, major = target
    path = root / OLDER_DIR / f"{lib}-{major}"
    names = [s.rsplit("@", 1)[0] for s in older_specs(root, lib, major)]
    if not all((path / "node_modules" / n / "package.json").is_file() for n in names):
        return None
    return OlderVersion(lib, major, path, tuple(names))


def older_versions_note(root: Path) -> str | None:
    older = older_ci_versions(root)
    if not older:
        return None
    parts = [f"{lib} {', '.join(map(str, majors))}" for lib, majors in older.items()]
    return (
        f"The project's CI also runs its tests with {'; '.join(parts)}, older than the version "
        "this run used. Assert only what holds on those versions too: a test that relies on "
        "something only the newer one does (React 18 running effects twice in Strict Mode, say) "
        "fails there even with the right fix."
    )
