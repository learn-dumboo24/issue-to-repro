"""A reproduction test a maintainer can commit before the bug is fixed.

The test is marked as an expected failure in the project's own runner: a strict `xfail` in pytest,
`test.failing` in Jest (28.1 and later), `test.fails` in Vitest. It passes in CI while the bug is
there and fails on purpose once a fix lands, which tells the fixer to drop the marker.

Some tests cannot be held back this way, and get no marked version: type-level tests (the type
checker, not the runner, decides them), tests that already carry a marker or use a table form
(`test.each`), and projects whose runner has no such marker. `mark` says why in its note.
"""

import ast
import json
import re
from dataclasses import dataclass
from pathlib import Path

from .tools import node


@dataclass(frozen=True)
class Marked:
    code: str | None  # the marked test, or None when it cannot be marked
    note: str  # how to use it, or why there is none
    runner: str  # pytest, jest, vitest, or "" when unknown


DEFAULT_REASON = "reproduces the reported bug; remove this marker once it is fixed"

# Jest added test.failing in 28.1.0 (https://jestjs.io/docs/api#testfailingname-fn-timeout).
JEST_FAILING_SINCE = (28, 1)
# Already marked, skipped, focused or table-driven: a second marker would change what runs.
JS_MODIFIED = re.compile(
    r"\b(?:it|test|describe)\s*\.\s*(?:each|fails|failing|skip|only|todo|concurrent|skipIf|runIf)\b"
    r"|\b(?:xit|xtest|fit|xdescribe|fdescribe)\s*\("
)
JS_TEST_CALL = re.compile(r"^(?P<indent>[ \t]*)(?P<fn>it|test)(?P<gap>\s*)\(", re.MULTILINE)
PYTEST_HELD = re.compile(r"\bpytest\.mark\.(?:xfail|skip|skipif)\b")


def mark(
    checkout: Path | None, test_path: str, test_code: str, reason: str = DEFAULT_REASON
) -> Marked:
    """The marked version of a reproduction test, for the runner the checkout uses."""
    if test_path.endswith(".py"):
        return mark_pytest(test_code, reason)
    runner, version = js_runner(checkout, test_path) if checkout else ("", None)
    if runner == "jest" and version is not None and version < JEST_FAILING_SINCE:
        shown = ".".join(str(p) for p in version)
        return Marked(None, f"Jest {shown} has no test.failing (added in 28.1)", runner)
    if runner not in ("jest", "vitest"):
        return Marked(None, "the project's test runner has no known expected-failure marker", "")
    jest_globals = (
        runner == "jest"
        and checkout is not None
        and _resolves(checkout, test_path, "@jest/globals")
    )
    return mark_js(test_code, runner, reason, jest_globals=jest_globals)


def mark_pytest(code: str, reason: str = DEFAULT_REASON) -> Marked:
    """Decorate each test function and Test* method with a strict xfail."""
    if PYTEST_HELD.search(code):
        return Marked(None, "the test already carries an xfail or skip marker", "pytest")
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return Marked(None, "the test does not parse", "pytest")
    targets: list[tuple[int, int]] = []  # (line number of the first decorator or def, column)

    def visit(body: list[ast.stmt]) -> None:
        for item in body:
            if isinstance(item, ast.FunctionDef | ast.AsyncFunctionDef):
                if item.name.startswith("test"):
                    first = item.decorator_list[0].lineno if item.decorator_list else item.lineno
                    targets.append((first, item.col_offset))
            elif isinstance(item, ast.ClassDef) and item.name.startswith("Test"):
                visit(item.body)

    visit(tree.body)
    if not targets:
        return Marked(None, "no test function to mark", "pytest")
    lines = code.splitlines()
    marker = f"@pytest.mark.xfail(strict=True, reason={json.dumps(reason)})"
    for lineno, col in sorted(targets, reverse=True):
        lines.insert(lineno - 1, " " * col + marker)
    if not _imports_pytest(tree):
        lines.insert(_import_line(tree), "import pytest")
    return Marked(
        "\n".join(lines) + "\n",
        "marked as a strict xfail: it passes while the bug is there and fails once it is fixed",
        "pytest",
    )


def mark_js(
    code: str, runner: str, reason: str = DEFAULT_REASON, *, jest_globals: bool = False
) -> Marked:
    """Turn each `it(` / `test(` call into `it.failing(` (Jest) or `it.fails(` (Vitest).

    With `jest_globals`, Jest's `it` and `test` are imported from `@jest/globals`: a setup file
    can replace the global ones with wrappers that lack `.failing` (React Hook Form's jest-preview
    `autoPreview` does)."""
    if node.is_type_test(code):
        return Marked(
            None,
            "it checks types, which the type checker decides, so a runner's marker cannot hold "
            "it back; commit it with the fix",
            runner,
        )
    if JS_MODIFIED.search(code):
        return Marked(
            None, "the test already uses a modified test call (each, skip, only...)", runner
        )
    method = "failing" if runner == "jest" else "fails"
    marked, count = JS_TEST_CALL.subn(lambda m: f"{m['indent']}{m['fn']}.{method}{m['gap']}(", code)
    if not count:
        return Marked(None, "no it( or test( call to mark", runner)
    header = f"// Expected to fail: {reason}.\n"
    if jest_globals and runner == "jest" and "@jest/globals" not in code:
        names = sorted({m["fn"] for m in JS_TEST_CALL.finditer(code)})
        header += f"import {{ {', '.join(names)} }} from '@jest/globals';\n"
    return Marked(
        header + marked,
        f"marked with test.{method}: it passes while the bug is there and fails once it is fixed",
        runner,
    )


def js_runner(checkout: Path, test_path: str) -> tuple[str, tuple[int, ...] | None]:
    """The runner that runs this test file, and its installed version."""
    package = node.test_package(checkout, checkout / test_path)
    fw = node.framework(package) or node.project_framework(checkout)
    if fw is None:
        return "", None
    for folder in (package, *package.parents):
        manifest = folder / "node_modules" / fw.value / "package.json"
        if manifest.is_file():
            return fw.value, _version(manifest)
        if folder == checkout:
            break
    return fw.value, None


def _resolves(checkout: Path, test_path: str, name: str) -> bool:
    """Whether `name` is installed where Node would find it from the test file."""
    folder = (checkout / test_path).parent
    while True:
        if (folder / "node_modules" / name / "package.json").is_file():
            return True
        if folder == checkout or folder == folder.parent:
            return False
        folder = folder.parent


def _version(manifest: Path) -> tuple[int, ...] | None:
    try:
        text = json.loads(manifest.read_text(encoding="utf-8")).get("version", "")
    except (OSError, ValueError):
        return None
    parts = re.match(r"(\d+)\.(\d+)", str(text))
    return (int(parts[1]), int(parts[2])) if parts else None


def _imports_pytest(tree: ast.Module) -> bool:
    return any(
        isinstance(item, ast.Import) and any(alias.name == "pytest" for alias in item.names)
        for item in tree.body
    )


def _import_line(tree: ast.Module) -> int:
    """Where `import pytest` goes: after the docstring and any __future__ imports."""
    index = 0
    for item in tree.body:
        is_doc = (
            isinstance(item, ast.Expr)
            and isinstance(item.value, ast.Constant)
            and isinstance(item.value.value, str)
        )
        is_future = isinstance(item, ast.ImportFrom) and item.module == "__future__"
        if not (is_doc or is_future):
            break
        index = item.end_lineno or item.lineno
    return index
