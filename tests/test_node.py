import json
import shutil
import subprocess
from datetime import UTC, datetime
from pathlib import Path

import pytest

from issue_to_repro.backtest import node_env
from issue_to_repro.backtest.mining import is_test_path, split_changed_files
from issue_to_repro.backtest.runner import issue_prompt
from issue_to_repro.config import Settings
from issue_to_repro.retrieval.chunking import chunk_checkout
from issue_to_repro.tools import node
from issue_to_repro.tools.code_search import search_code
from issue_to_repro.tools.isolation import (
    NODE_MARKER,
    NODE_RUN_SCRIPT,
    node_binary,
    node_docker_command,
)
from issue_to_repro.tools.sandbox import run_reproduction


@pytest.fixture(autouse=True)
def _no_release_index(monkeypatch):
    """Tests never fetch Node's release list; era_patch then keeps the listed version."""

    def offline(install_dir=None):
        raise OSError("offline in tests")

    monkeypatch.setattr(node_env, "release_index", offline)


def report(failed=0, passed=0, suites=None):
    return json.dumps(
        {
            "numFailedTests": failed,
            "numPassedTests": passed,
            "numTotalTests": failed + passed,
            "testResults": suites
            if suites is not None
            else [
                {
                    "status": "failed" if failed else "passed",
                    "message": "",
                    "assertionResults": [
                        {"status": "failed", "fullName": "it breaks", "failureMessages": ["boom"]}
                    ]
                    * failed
                    + [{"status": "passed", "fullName": "it works"}] * passed,
                }
            ],
        }
    )


@pytest.mark.parametrize(
    ("code", "output", "outcome"),
    [
        (1, "log line\n" + report(failed=1), "failed"),
        (0, report(passed=2), "passed"),
        (1, report(failed=1, passed=1), "partial"),
        (1, report(suites=[{"status": "failed", "message": "Cannot find module"}]), "invalid"),
        (0, report(), "invalid"),
        (1, "Error: config could not load", "error"),
        (0, "no report at all", "invalid"),
        (1, report(passed=1), "error"),
    ],
)
def test_classify(code, output, outcome):
    assert node.classify(code, output) == outcome


def test_failure_summary_reads_the_report():
    text = node.failure_summary("noise " + report(failed=1))
    assert "failed: it breaks" in text and "boom" in text and "1 failed, 0 passed" in text
    assert node.failure_summary("plain output") == "plain output"
    assert node.find_report('{"numFailedTests": oops') is None
    pretty = json.dumps(json.loads(report(failed=1)), indent=2)  # older vitest indents it
    assert node.classify(1, "log\n" + pretty) == "failed"


def project(root: Path, deps=None, files=None, extra=None) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    data = {"name": "demo", "devDependencies": deps if deps is not None else {"vitest": "^1"}}
    data.update(extra or {})
    (root / "package.json").write_text(json.dumps(data))
    for name, text in (files or {}).items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(text)
    return root


def test_detection_and_naming(tmp_path):
    vitest = project(
        tmp_path / "a", files={"test/x.test.ts": "", "test/y.test.ts": "", "z.spec.js": ""}
    )
    assert node.is_node_checkout(vitest) and node.framework(vitest) is node.Framework.VITEST
    assert node.test_extension(vitest) == ".test.ts"
    jest = project(tmp_path / "b", deps={}, extra={"scripts": {"test": "jest --ci"}})
    assert node.framework(jest) is node.Framework.JEST and node.test_extension(jest) == ".test.js"
    assert node.framework(project(tmp_path / "c", deps={})) is None
    (tmp_path / "c" / "tsconfig.json").write_text("{}")
    assert node.test_extension(tmp_path / "c") == ".test.ts"
    python = project(tmp_path / "d", files={"pyproject.toml": ""})
    assert not node.is_node_checkout(python)
    assert node.package_json(tmp_path / "missing") == {}
    assert "issue-repro-<issue number>.test.ts" in node.setup_note(vitest)
    assert node.TEST_NAME.match("issue-repro-12.test.tsx") and not node.TEST_NAME.match("x.test.js")


def test_framework_entry_and_arguments(tmp_path):
    root = project(tmp_path / "p")
    with pytest.raises(ValueError, match="not installed"):
        node.framework_entry(root, node.Framework.VITEST)
    pkg = root / "node_modules" / "vitest"
    pkg.mkdir(parents=True)
    (pkg / "package.json").write_text(json.dumps({"bin": {"vitest": "vitest.mjs"}}))
    (pkg / "vitest.mjs").write_text("")
    assert node.framework_entry(root, node.Framework.VITEST) == pkg / "vitest.mjs"
    assert "--reporter=json" in node.test_arguments(node.Framework.VITEST, "t.test.ts")
    assert "--json" in node.test_arguments(node.Framework.JEST, "t.test.js")


FAKE_RUNNER = """
const fs = require("fs");
const file = process.argv[3];
const code = fs.readFileSync(file, "utf8");
const failed = code.includes("FAIL") ? 1 : 0;
const report = {numFailedTests: failed, numPassedTests: 1 - failed, numTotalTests: 1,
  testResults: [{status: failed ? "failed" : "passed", message: "",
    assertionResults: [{status: failed ? "failed" : "passed", fullName: "t", failureMessages: failed ? ["expected 4"] : []}]}]};
console.log(JSON.stringify(report));
process.exit(failed);
"""


@pytest.mark.skipif(shutil.which("node") is None, reason="needs node")
def test_run_reproduction_in_a_node_checkout(workspace):
    root = project(workspace / "js")
    pkg = root / "node_modules" / "vitest"
    pkg.mkdir(parents=True)
    (pkg / "package.json").write_text(json.dumps({"bin": "runner.cjs"}))
    (pkg / "runner.cjs").write_text(FAKE_RUNNER)
    failing = run_reproduction(str(root), "test/issue-repro-1.test.ts", "// FAIL\n")
    assert failing["verdict"] == "reproduced" and "expected 4" in failing["last_output_tail"]
    assert run_reproduction(str(root), "test/issue-repro-1.test.ts", "// ok\n")["verdict"] == (
        "not_reproduced"
    )
    with pytest.raises(ValueError, match=r"issue-repro\*\.test\.js"):
        run_reproduction(str(root), "test_issue_repro_1.py", "")


FAKE_TSC = """
const fs = require("fs");
const config = JSON.parse(fs.readFileSync(process.argv[3], "utf8"));
const file = config.files[0];
if (fs.readFileSync(file, "utf8").includes("BADTYPE")) {
  console.log(file + "(2,5): error TS2344: Type 'number' does not satisfy 'Expected: number'.");
  console.log(file + "(1,7): error TS6133: 'unused' is declared but its value is never read.");
  console.log("src/other.ts(9,1): error TS2322: Type 'string' is not assignable to 'number'.");
  process.exit(2);
}
"""


@pytest.mark.skipif(shutil.which("node") is None, reason="needs node")
def test_a_type_assertion_is_checked_with_tsc(workspace):
    """zod#4840: vitest's expectTypeOf is a no-op at runtime, and its typecheck mode reported the
    file as passing, so a type-level test is also checked with the project's tsc."""
    root = project(workspace / "js")
    pkg = root / "node_modules" / "vitest"
    pkg.mkdir(parents=True)
    (pkg / "package.json").write_text(json.dumps({"bin": "runner.cjs"}))
    (pkg / "runner.cjs").write_text(FAKE_RUNNER)
    ts = root / "node_modules" / "typescript"
    (ts / "bin").mkdir(parents=True)
    (ts / "package.json").write_text(json.dumps({"bin": {"tsc": "bin/tsc", "tsserver": "x"}}))
    (ts / "bin" / "tsc").write_text(FAKE_TSC)
    (root / "tsconfig.json").write_text("{}")
    test = "test/issue-repro-1.test.ts"

    failing = run_reproduction(str(root), test, "expectTypeOf<BADTYPE>()\n")
    assert failing["verdict"] == "reproduced"
    tail = failing["last_output_tail"]
    assert "2:5 TS2344" in tail and "TS6133" not in tail and "other.ts" not in tail
    assert not (root / node.TYPE_CHECK_CONFIG).exists()
    # The fixed types: tsc is clean, so the test passes.
    assert run_reproduction(str(root), test, "expectTypeOf<OK>()\n")["verdict"] == "not_reproduced"
    # A runtime test is not type-checked.
    assert run_reproduction(str(root), test, "// BADTYPE\n")["verdict"] == "not_reproduced"


def test_type_check_helpers(tmp_path):
    root = tmp_path
    (root / "tsconfig.json").write_text("{}")
    pkg = root / "packages" / "z"
    (pkg / "src" / "tests").mkdir(parents=True)
    target = pkg / "src" / "tests" / "issue-repro-1.test.ts"
    assert node.tsconfig_for(root, target) == root / "tsconfig.json"
    (pkg / "tsconfig.json").write_text("{}")
    (pkg / "tsconfig.test.json").write_text("{}")
    base = node.tsconfig_for(root, target)
    assert base == pkg / "tsconfig.test.json"
    config = node.type_check_config(base, target)
    assert config["extends"] == "./tsconfig.test.json"
    assert config["files"] == ["src/tests/issue-repro-1.test.ts"]
    assert config["compilerOptions"]["noEmit"] is True
    assert node.is_type_test("// @ts-expect-error\nfoo(1)") and not node.is_type_test("expect(1)")
    out = "src/tests/issue-repro-1.test.ts(3,9): error TS2578: Unused '@ts-expect-error' directive."
    assert node.type_errors(out, pkg, target) == ["3:9 TS2578 Unused '@ts-expect-error' directive."]


def test_node_docker_command_keeps_the_checkout_read_only(tmp_path):
    root = project(tmp_path / "p")
    settings = Settings(node_install_dir=str(tmp_path / "node"))
    with pytest.raises(ValueError, match="standalone node"):
        node_docker_command(root, ["node", "x"], settings, "n", 30)
    binary = tmp_path / "node" / "node-v22-linux-x64" / "bin" / "node"
    (root / NODE_MARKER).write_text(str(binary) + "\n")
    assert node_binary(root) == str(binary)
    command = node_docker_command(root, [str(binary), "x"], settings, "n", 30)
    assert f"{root}:{root}:ro" in command and "--network" in command and "none" in command
    assert command[-2:] == [str(binary), "x"]
    assert "CI=true" not in command


def test_era_and_install_commands(tmp_path):
    assert node_env.era_node(datetime(2021, 6, 1, tzinfo=UTC)) == "14.21.3"
    assert node_env.era_node(datetime(2019, 1, 1, tzinfo=UTC)) == "12.22.12"
    assert node_env.era_node(None) == node_env.NODE_LTS[-1][0]
    pinned = project(tmp_path / "n", files={".nvmrc": "v18.2\n"})
    assert node_env.pinned_major(pinned) == 18 and node_env.node_version(pinned, None) == "18.20.8"
    assert node_env.node_version(project(tmp_path / "o", files={".nvmrc": "lts/*"}), None)
    old = datetime(2021, 6, 1, tzinfo=UTC)
    needs_24 = project(tmp_path / "e", extra={"devEngines": {"runtime": {"version": "^24"}}})
    assert node_env.node_version(needs_24, old) == "24.24.0"
    needs_20 = project(tmp_path / "f", extra={"engines": {"node": ">=20.11"}})
    assert node_env.node_version(needs_20, old).startswith("20.")
    assert node_env.required_major(project(tmp_path / "g")) is None

    def command(files=None, extra=None):
        root = project(tmp_path / f"c{len(list(tmp_path.iterdir()))}", files=files, extra=extra)
        return node_env.install_command(root, "2023-01-01")

    assert command(files={"package-lock.json": "{}"})[0][:2] == ["npm", "ci"]
    assert "--before=2023-01-01" in command()[0]
    assert command(files={"pnpm-lock.yaml": "lockfileVersion: '6.0'\n"})[0][3] == "pnpm@8"
    assert command(extra={"packageManager": "pnpm@9.1.0+sha"})[0][3] == "pnpm@9.1.0"
    dev = {"devEngines": {"packageManager": {"name": "pnpm", "version": "^10.2"}}}
    assert command(extra=dev)[0][3] == "pnpm@10.2"
    yarn1 = command(files={"yarn.lock": "# yarn lockfile v1\n"})
    assert yarn1[0][:5] == ["npx", "--yes", "-p", "yarn@1", "yarn"]
    assert yarn1[1]["YARN_NODE_LINKER"] == "node-modules"
    old = node_env.install_command(tmp_path / f"c{len(list(tmp_path.iterdir())) - 1}", None, True)
    assert old[0][:4] == ["npx", "-p", "yarn@1", "yarn"]
    berry = command(files={"yarn.lock": "", ".yarnrc.yml": "yarnPath: .yarn/releases/yarn-4.cjs\n"})
    assert berry[0] == ["node", ".yarn/releases/yarn-4.cjs", "install"]
    assert "@yarnpkg/cli-dist@4.1.0" in command(extra={"packageManager": "yarn@4.1.0"})[0]


def test_install_node_env_writes_the_marker(tmp_path):
    root = project(tmp_path / "p")
    calls = []

    def run(command, env, cwd):
        calls.append((command, cwd))
        pkg = root / "node_modules" / "vitest"
        pkg.mkdir(parents=True)
        (pkg / "package.json").write_text(json.dumps({"bin": "v.mjs"}))
        (pkg / "v.mjs").write_text("")

    binary = tmp_path / "node" / "bin" / "node"
    assert node_env.install_node_env(root, None, run, node=binary) == binary
    assert calls == [(["npm", "install", "--ignore-scripts", "--no-audit", "--no-fund"], root)]
    assert (root / NODE_MARKER).read_text().strip() == str(binary)
    bare = project(tmp_path / "q", deps={})
    with pytest.raises(ValueError, match="names vitest or jest"):
        node_env.install_node_env(bare, None, lambda c, e, d: None, node=binary)


def test_pnpm_fallbacks_for_lockfile_9_and_a_broken_lockfile(tmp_path):
    # Preact Signals: lockfile 9.0, no pin, installs only with pnpm 11. zod's main: pinned to nub,
    # workspaces in package.json, a lockfile no pnpm takes frozen.
    root = project(
        tmp_path / "p",
        files={"pnpm-lock.yaml": "lockfileVersion: '9.0'\n"},
        extra={"packageManager": "nub@0.8.3", "workspaces": ["packages/*"]},
    )
    tried = []

    def run(command, env, cwd):
        tried.append(command)
        assert env["npm_config_package_manager_strict"] == "false"
        if "--no-frozen-lockfile" not in command:
            raise subprocess.CalledProcessError(1, command)
        pkg = root / "node_modules" / "vitest"
        pkg.mkdir(parents=True)
        (pkg / "package.json").write_text(json.dumps({"bin": "v.mjs"}))
        (pkg / "v.mjs").write_text("")

    node_env.install_node_env(root, None, run, node=tmp_path / "node" / "bin" / "node")
    assert [c[3] for c in tried] == ["pnpm@9", "pnpm@10", "pnpm@11", "pnpm@9"]
    assert "--no-frozen-lockfile" in tried[-1] and "--frozen-lockfile" in tried[0]
    assert (root / "pnpm-workspace.yaml").read_text() == 'packages:\n  - "packages/*"\n'

    failing = project(tmp_path / "q", files={"package-lock.json": "{}"})

    def broken(command, env, cwd):
        raise subprocess.CalledProcessError(1, command)

    with pytest.raises(subprocess.CalledProcessError):
        node_env.install_node_env(failing, None, broken, node=tmp_path / "n")
    pinned = project(tmp_path / "r", files={"pnpm-lock.yaml": "lockfileVersion: '9.0'\n",
                     "pnpm-workspace.yaml": "packages: []\n"},
                     extra={"packageManager": "pnpm@10.4.0", "workspaces": ["x"]})  # fmt: skip
    assert [c[0][3] for c in node_env.install_commands(pinned, None)] == ["pnpm@10.4.0"] * 2
    node_env.pnpm_workspace_from_package_json(pinned)
    assert (pinned / "pnpm-workspace.yaml").read_text() == "packages: []\n"  # kept as it is


def test_setup_errors_keep_the_cause_at_the_end():
    from issue_to_repro.backtest.checkout import setup_error_text

    text = setup_error_text(RuntimeError("x"), "npm WARN deprecated\n" * 500 + "ERR the real cause")
    assert len(text) <= 2_000 and text.endswith("ERR the real cause") and "[...]" in text
    assert setup_error_text(RuntimeError("x"), "short") == "RuntimeError: short"


def test_a_node_release_put_in_place_by_another_prepare_is_used(tmp_path, monkeypatch):
    import shutil

    binary = tmp_path / "node-v1.2.4-linux-x64" / "bin" / "node"

    def fake_run(command, **kwargs):
        archive = Path(command[3])
        folder = archive.parent / "node-v1.2.4-linux-x64" / "bin"
        folder.mkdir(parents=True)
        (folder / "node").write_text("")
        import tarfile

        with tarfile.open(archive, "w:xz") as tar:
            tar.add(folder.parent, arcname="node-v1.2.4-linux-x64")
        shutil.rmtree(folder.parent)
        binary.parent.mkdir(parents=True)  # the other prepare finished first
        binary.write_text("")

    monkeypatch.setattr(node_env.subprocess, "run", fake_run)
    assert node_env.standalone_node("1.2.4", str(tmp_path)) == binary


def test_standalone_node_is_reused_when_present(tmp_path):
    binary = tmp_path / "node-v1.2.3-linux-x64" / "bin" / "node"
    binary.parent.mkdir(parents=True)
    binary.write_text("")
    assert node_env.standalone_node("1.2.3", str(tmp_path)) == binary.resolve()


def test_mining_search_chunking_and_prompt_know_javascript(workspace):
    source, tests = split_changed_files(
        [
            "src/a.ts",
            "src/b.test.ts",
            "packages/x/test/c.js",
            "types.d.ts",
            "typings/index.test-d.ts",
            "docs/x.md",
            "lib/__tests__/d.js",
        ]
    )
    assert source == ("src/a.ts", "types.d.ts") and len(tests) == 4 and is_test_path("tests/x.py")
    root = project(
        workspace / "js",
        files={"src/a.ts": "export const answer = 42\n", "package-lock.json": "{}"},
    )
    assert search_code(str(root), "answer")[0]["path"] == "src/a.ts"
    assert [c.path for c in chunk_checkout(root)] == ["src/a.ts"]
    assert "tested with vitest" in issue_prompt("o/r#1", "t", "b", root)


def test_typecheck_twins_do_not_hide_a_failure():
    """Vitest's typecheck mode reports a passing type-only twin of each test; it must not turn a
    real failure into a partial run, and a failing twin is a real type error."""
    twin = {"status": "passed", "fullName": "it breaks", "meta": {"typecheck": True}}
    runtime = {"status": "failed", "fullName": "it breaks", "failureMessages": ["boom"]}
    suites = [
        {"status": "failed", "message": "", "assertionResults": [runtime]},
        {"status": "passed", "message": "", "assertionResults": [twin]},
    ]
    output = json.dumps(
        {"numFailedTests": 1, "numPassedTests": 1, "numTotalTests": 2, "testResults": suites}
    )
    assert node.classify(1, output) == "failed"
    assert node.failure_summary(output).endswith("1 failed, 0 passed, 1 total")
    broken_types = dict(twin, status="failed", failureMessages=["TS2322"])
    suites[1]["assertionResults"] = [broken_types]
    suites[0]["assertionResults"] = [dict(runtime, status="passed")]
    output = json.dumps({"numTotalTests": 2, "testResults": suites})
    assert node.classify(1, output) == "partial"  # untitled: cannot tell they are twins
    # zod#5678: a type-level test passes at runtime by design; its failing twin is the result.
    suites[1]["assertionResults"] = [dict(broken_types, title="it breaks")]
    suites[0]["assertionResults"] = [dict(runtime, status="passed", title="it breaks")]
    output = json.dumps({"numTotalTests": 2, "testResults": suites})
    assert node.classify(1, output) == "failed"
    assert node.failure_summary(output).endswith("1 failed, 0 passed, 1 total")


def test_typecheck_mode_exit_code_after_a_clean_report_is_a_pass():
    """Vitest exits 1 for a type checker error outside the test even when every test passed."""
    suites = [
        {"status": "passed", "assertionResults": [{"status": "passed", "fullName": "it works"}]},
        {
            "status": "passed",
            "assertionResults": [
                {"status": "passed", "fullName": "it works", "meta": {"typecheck": True}}
            ],
        },
    ]
    output = json.dumps({"numTotalTests": 2, "success": True, "testResults": suites})
    assert node.classify(1, output) == "passed"
    without_twins = json.dumps({"numTotalTests": 1, "success": True, "testResults": suites[:1]})
    assert node.classify(1, without_twins) == "error"


def test_host_node_options_stay_out_of_test_runs(monkeypatch):
    """A host flag such as --use-openssl-ca is refused in worker threads and broke old vitest."""
    from issue_to_repro.tools.sandbox import node_test_env

    monkeypatch.setenv("NODE_OPTIONS", "--use-openssl-ca")
    env = node_test_env()
    assert "NODE_OPTIONS" not in env


def test_test_runs_do_not_claim_to_be_ci(monkeypatch):
    """immutable-js resolves its own package to an unbuilt dist/ file when CI is set."""
    from issue_to_repro.tools.sandbox import node_test_env

    monkeypatch.setenv("CI", "true")
    assert "CI" not in node_test_env()


def _write(path: Path, data: dict) -> None:
    path.mkdir(parents=True, exist_ok=True)
    (path / "package.json").write_text(json.dumps(data))


def test_monorepo_whose_root_holds_only_tooling(tmp_path):
    """remeda: the root lists workspaces and tooling; vitest is in packages/remeda."""
    _write(tmp_path, {"workspaces": ["packages/*"], "devDependencies": {"prettier": "1"}})
    _write(tmp_path / "packages" / "remeda", {"devDependencies": {"vitest": "4"}})
    _write(tmp_path / "packages" / "docs", {"dependencies": {"react": "19"}})
    bin_dir = tmp_path / "node_modules" / "vitest"  # hoisted to the root
    _write(bin_dir, {"bin": {"vitest": "vitest.mjs"}})
    (bin_dir / "vitest.mjs").write_text("")
    test = tmp_path / "packages" / "remeda" / "src" / "issue-repro-1.test.ts"
    test.parent.mkdir(parents=True)
    test.write_text("")

    assert node.framework(tmp_path) is None
    assert node.project_framework(tmp_path) is node.Framework.VITEST
    package = node.test_package(tmp_path, test)
    assert package == tmp_path / "packages" / "remeda"
    assert node.framework_entry(package, node.Framework.VITEST, tmp_path) == bin_dir / "vitest.mjs"
    assert "vitest" in node.setup_note(tmp_path)


def test_pnpm_workspace_file_and_a_root_that_runs_the_tests(tmp_path):
    _write(tmp_path, {"devDependencies": {"vitest": "2"}})
    (tmp_path / "pnpm-workspace.yaml").write_text("packages:\n  - 'packages/*'\n  - \"!x\"\n")
    _write(tmp_path / "packages" / "zod", {"devDependencies": {"vitest": "2"}})
    assert node.workspace_packages(tmp_path) == [tmp_path / "packages" / "zod"]
    test = tmp_path / "packages" / "zod" / "issue-repro-1.test.ts"
    assert node.test_package(tmp_path, test) == tmp_path  # the root config knows the workspace


def _git(root: Path, *args: str) -> str:
    import subprocess

    done = subprocess.run(
        ["git", "-C", str(root), "-c", "user.name=t", "-c", "user.email=t@t", *args],
        check=True,
        capture_output=True,
        text=True,
    )
    return done.stdout.strip()


def test_fix_check_installs_a_fix_s_dependency_changes(tmp_path, monkeypatch):
    """remeda#719: the fix bumped type-fest; without the bump the fixed code still fails."""
    from issue_to_repro.backtest import node_env as env_module
    from issue_to_repro.backtest import runner
    from issue_to_repro.backtest.dataset import Case

    root = tmp_path / "repo"
    _write(root, {"devDependencies": {"vitest": "1"}, "dependencies": {"type-fest": "4.18"}})
    (root / "src.ts").write_text("bug\n")
    _git(root, "init", "-q")
    _git(root, "add", ".")
    _git(root, "commit", "-qm", "base")
    base = _git(root, "rev-parse", "HEAD")
    _write(root, {"devDependencies": {"vitest": "1"}, "dependencies": {"type-fest": "4.20"}})
    (root / "src.ts").write_text("fixed\n")
    _git(root, "commit", "-qam", "fix")
    fix = _git(root, "rev-parse", "HEAD")
    _git(root, "checkout", "-q", base)
    case = Case("o/r", 1, "t", "b", (), "u", "2024-01-01", fix, base, "2024-01-02", "fix",
                ("src.ts",), ())  # fmt: skip

    assert runner.dependency_changes(root, case) == ["package.json"]
    installs: list[str] = []
    monkeypatch.setattr(
        env_module,
        "install_node_env",
        lambda r, when, node=None: installs.append(
            json.loads((r / "package.json").read_text())["dependencies"]["type-fest"]
        ),
    )
    seen: list[str] = []
    monkeypatch.setattr(
        runner,
        "rerun_test",
        lambda r, t: seen.append((root / "src.ts").read_text()) or {"runs": ["passed"]},
    )
    assert runner.check_against_fix(root, case, "issue-repro-1.test.ts") == ["passed"]
    assert seen == ["fixed\n"]
    assert installs == ["4.20", "4.18"]  # the fix's dependencies, then the base's again
    assert (root / "src.ts").read_text() == "bug\n"


def test_fix_check_spots_a_fix_tree_that_does_not_build(tmp_path, monkeypatch):
    """immer#502: the fix commit imports a module its own tree lacks, so no test loads on it. A test
    the project already had fails to load too, on the fix but not on the base: no verdict."""
    from issue_to_repro.backtest import runner
    from issue_to_repro.backtest.dataset import Case

    root = tmp_path / "repo"
    _write(root, {"devDependencies": {"jest": "29"}})
    (root / "__tests__").mkdir()
    (root / "__tests__" / "base.test.ts").write_text("old test\n")
    (root / "src.ts").write_text("bug\n")
    _git(root, "init", "-q")
    _git(root, "add", ".")
    _git(root, "commit", "-qm", "base")
    base = _git(root, "rev-parse", "HEAD")
    (root / "src.ts").write_text("import './missing'\n")
    _git(root, "commit", "-qam", "fix")
    fix = _git(root, "rev-parse", "HEAD")
    _git(root, "checkout", "-q", base)
    case = Case("o/r", 1, "t", "b", (), "u", "2024-01-01", fix, base, "2024-01-02", "fix",
                ("src.ts",), ())  # fmt: skip
    (root / "__tests__" / "issue-repro-1.test.ts").write_text("agents' test\n")

    def run(r, t):
        broken = "missing" in (root / "src.ts").read_text()
        return {"runs": ["invalid" if broken else "failed"]}

    monkeypatch.setattr(runner, "rerun_test", run)
    runs = runner.check_against_fix(root, case, "__tests__/issue-repro-1.test.ts")
    assert runs == ["invalid", runner.FIX_BROKEN]
    assert runner.fix_verdict(runs) is None
    assert not (root / "__tests__" / "issue-repro-control.test.ts").exists()
    # A test that fails to load only on the fix is a wrong test: the verdict stays False.
    assert runner.fix_verdict(["invalid"]) is False and runner.fix_verdict(["passed"]) is True


def test_fix_check_removes_a_file_the_fix_deletes(tmp_path, monkeypatch):
    """zod#414: the fix deletes src/defaultErrorMap.ts, which cannot be checked out from it."""
    from issue_to_repro.backtest import runner
    from issue_to_repro.backtest.dataset import Case

    root = tmp_path / "repo"
    _write(root, {"devDependencies": {"vitest": "1"}})
    (root / "old.ts").write_text("old\n")
    (root / "src.ts").write_text("bug\n")
    _git(root, "init", "-q")
    _git(root, "add", ".")
    _git(root, "commit", "-qm", "base")
    base = _git(root, "rev-parse", "HEAD")
    _git(root, "rm", "-q", "old.ts")
    (root / "src.ts").write_text("fixed\n")
    _git(root, "commit", "-qam", "fix")
    fix = _git(root, "rev-parse", "HEAD")
    _git(root, "checkout", "-q", base)
    case = Case("o/r", 1, "t", "b", (), "u", "2024-01-01", fix, base, "2024-01-02", "fix",
                ("old.ts", "src.ts"), ())  # fmt: skip
    seen = []
    monkeypatch.setattr(
        runner,
        "rerun_test",
        lambda r, t: (
            seen.append(((root / "old.ts").exists(), (root / "src.ts").read_text()))
            or {"runs": ["passed"]}
        ),
    )
    assert runner.check_against_fix(root, case, "issue-repro-1.test.ts") == ["passed"]
    assert seen == [(False, "fixed\n")]
    assert (root / "old.ts").read_text() == "old\n"  # the base is restored
    # jotai#1668: with the fix it passes on React 18 but fails on 17, which the CI also runs.
    on_older: list[str] = []
    monkeypatch.setattr(node, "older_version", lambda r: "React 17")
    monkeypatch.setattr(runner, "rerun_on_older", lambda r, t: on_older.append(t) or ["failed"])
    runs = runner.check_against_fix(root, case, "issue-repro-1.test.ts")
    assert runs == ["passed", runner.FAILS_ON_OLDER] and runner.fix_verdict(runs) is False
    assert on_older == ["issue-repro-1.test.ts"]


def test_setup_note_offers_an_existing_test_s_imports(tmp_path):
    """The reproducer copies an existing test's imports instead of searching for them."""
    _write(tmp_path, {"devDependencies": {"vitest": "1"}})
    (tmp_path / "vitest.config.ts").write_text("export default { test: { globals: true } }")
    tests = tmp_path / "test"
    tests.mkdir()
    (tests / "query.test.ts").write_text(
        'import { describe } from "vitest";\nimport {\n  stringifyQuery,\n} from "../src";\n\ndescribe("q", () => {});\n'
    )
    (tests / "join.test.ts").write_text('import { joinURL } from "../src";\n')
    (tests / "issue-repro-1.test.ts").write_text('import { x } from "../src";\n')
    (tests / "fixture").mkdir()
    (tests / "fixture" / "data.ts").write_text("export const a = 1;\n")

    note = node.setup_note(tmp_path, "stringifyQuery drops an empty array")
    assert "test/query.test.ts" in note
    assert '} from "../src";\n```' in note  # the whole multi-line import, nothing after it
    assert "describe, it and expect are globals" in note
    assert node.existing_tests(tmp_path) == [tests / "join.test.ts", tests / "query.test.ts"]
    assert node.example_test(tmp_path, "nothing matches")[0] == "test/join.test.ts"
    assert "type-checks the test file" not in note  # no TypeScript installed
    ts = tmp_path / "node_modules" / "typescript"
    ts.mkdir(parents=True)
    (ts / "package.json").write_text(json.dumps({"bin": {"tsc": "bin/tsc", "tsserver": "x"}}))
    (ts / "bin").mkdir()
    (ts / "bin" / "tsc").write_text("")
    assert "type-checks the test file" in node.setup_note(tmp_path)


def test_setup_note_without_tests(tmp_path):
    _write(tmp_path, {"devDependencies": {"jest": "29"}})
    assert node.example_test(tmp_path, "x") is None
    assert "tested with jest" in node.setup_note(tmp_path)


def test_era_patch_is_the_release_out_at_the_time(monkeypatch):
    """dayjs#779 (January 2020): Babel 7.8 from its lockfile fails on Node 12.17 and later."""
    index = [
        {"version": "v12.22.12", "date": "2022-04-05"},
        {"version": "v12.14.1", "date": "2020-01-07"},
        {"version": "v12.9.0", "date": "2019-08-20"},
        {"version": "v13.6.0", "date": "2020-01-07"},
    ]
    monkeypatch.setattr(node_env, "release_index", lambda install_dir=None: index)
    when = datetime(2020, 1, 19, tzinfo=UTC)
    assert node_env.era_patch("12.22.12", when) == "12.14.1"
    assert node_env.era_patch("12.22.12", None) == "12.22.12"
    assert node_env.era_patch("14.21.3", when) == "14.21.3"  # nothing of 14 out yet

    def offline(install_dir=None):
        raise OSError("no network")

    monkeypatch.setattr(node_env, "release_index", offline)
    assert node_env.era_patch("12.22.12", when) == "12.22.12"


def test_release_index_is_cached(tmp_path, monkeypatch):
    monkeypatch.undo()
    (tmp_path / "index.json").write_text('[{"version": "v20.1.0", "date": "2023-05-03"}]')
    assert node_env.release_index(str(tmp_path))[0]["version"] == "v20.1.0"


def _ts_jest_load(errors: str, name: str = "/w/__tests__/issue-repro-1.test.ts") -> str:
    message = (
        "  ● Test suite failed to run\n\n    TypeScript diagnostics (customize using "
        "`[jest-config].globals.ts-jest.diagnostics` option):\n" + errors
    )
    return report(suites=[{"name": name, "status": "failed", "message": message}])


@pytest.mark.parametrize(
    ("errors", "outcome"),
    [
        # ts-jest's own type check of the test file: a type-level reproduction (immer#839)
        (
            (
                "    \x1b[96m__tests__/issue-repro-1.test.ts\x1b[0m:\x1b[93m9\x1b[0m:\x1b[93m1\x1b[0m"
                " - \x1b[91merror\x1b[0m\x1b[90m TS2589: \x1b[0mType instantiation is excessively deep."
            ),
            "failed",
        ),
        (
            "    __tests__/issue-repro-1.test.ts:3:20 - error TS2307: Cannot find module '../x'.",
            "invalid",
        ),
        ("    __tests__/issue-repro-1.test.ts:3:1 - error TS1005: ';' expected.", "invalid"),
        # a test runner global the test never declares: how the test is written, not the bug
        (
            "    __tests__/issue-repro-1.test.ts:2:5 - error TS2304: Cannot find name 'expect'.",
            "invalid",
        ),
        (
            "    __tests__/issue-repro-1.test.ts:2:1 - error TS2582: Cannot find name 'it'.",
            "invalid",
        ),
        ("    src/index.ts:3:1 - error TS2322: Type 'a' is not assignable to type 'b'.", "invalid"),
        ("    no located errors here", "invalid"),
    ],
)
def test_a_ts_jest_type_error_in_the_test_file_is_a_failure(errors, outcome):
    assert node.classify(1, _ts_jest_load(errors)) == outcome


def test_an_older_ts_jest_type_error_without_a_header_is_a_failure():
    """ts-jest 27 prints the diagnostic alone, with no "TypeScript diagnostics" line (zod#1406)."""
    message = (
        "  ● Test suite failed to run\n\n    \x1b[96msrc/__tests__/issue-repro-1.test.ts\x1b[0m:"
        "\x1b[93m10\x1b[0m:\x1b[93m7\x1b[0m - \x1b[91merror\x1b[0m\x1b[90m TS2322: \x1b[0mType"
        " '{ fatal: true }' is not assignable to type 'ZodIssue'.\n"
    )
    output = report(
        suites=[
            {
                "name": "/w/src/__tests__/issue-repro-1.test.ts",
                "status": "failed",
                "message": message,
            }
        ]
    )
    assert node.classify(1, output) == "failed"
    load_error = report(
        suites=[
            {
                "name": "/w/src/__tests__/issue-repro-1.test.ts",
                "status": "failed",
                "message": "  ● Test suite failed to run\n\n    Cannot find module '../x'\n",
            }
        ]
    )
    assert node.classify(1, load_error) == "invalid"


def test_a_package_whose_entry_is_unbuilt_is_marked_for_a_build(tmp_path):
    """Old redux points main at lib/redux.js, which only its build script makes."""
    unbuilt = _package(tmp_path / "a", {"main": "lib/x.js", "scripts": {"build": "rollup -c"}})
    assert node_env.entry_needs_build(unbuilt)
    built = _package(tmp_path / "b", {"main": "lib/x.js", "scripts": {"build": "rollup -c"}})
    (built / "lib").mkdir()
    (built / "lib" / "x.js").write_text("")
    assert not node_env.entry_needs_build(built)
    assert not node_env.entry_needs_build(_package(tmp_path / "c", {"main": "lib/x.js"}))


def test_ts_check_in_a_javascript_test_asks_for_a_type_check():
    assert node.is_type_test("// @ts-check\nimport { createStore } from '../'\n")
    assert not node.is_type_test("import { createStore } from '../'\n")


def test_a_test_that_cannot_load_the_unbuilt_package_runs_again_after_the_build(
    tmp_path, monkeypatch
):
    import subprocess

    from issue_to_repro.tools import sandbox
    from issue_to_repro.tools.isolation import BUILD_MARKER

    root = tmp_path / "p"
    root.mkdir()
    target = root / "test" / "issue-repro-1.spec.js"
    target.parent.mkdir()
    target.write_text("import { x } from '../'\n")
    calls: list[bool] = []

    def fake_exec(
        root_, cwd, args, timeout_s, build_first=False, env=None, build_dirs=(".",), older=None
    ):
        calls.append(build_first)
        out = (
            "failed: x" if build_first else "Cannot find module '../' from 'issue-repro-1.spec.js'"
        )
        return subprocess.CompletedProcess(args, 1, out, "")

    monkeypatch.setattr(sandbox, "_node_exec", fake_exec)
    monkeypatch.setattr(node, "test_package", lambda r, t: r)
    monkeypatch.setattr(node, "framework", lambda p: "jest")
    monkeypatch.setattr(node, "framework_entry", lambda p, fw, r: p / "jest.js")
    monkeypatch.setattr(node, "test_arguments", lambda fw, rel, config=None: [rel])
    monkeypatch.setattr(
        node, "classify", lambda code, out: "failed" if "failed:" in out else "invalid"
    )
    monkeypatch.setattr(node, "failure_summary", lambda out: out)

    outcome, _ = sandbox._run_node_once(root, target, 30)
    assert calls == [False] and outcome is sandbox.RunOutcome.INVALID  # no marker: no build
    calls.clear()
    (root / BUILD_MARKER).write_text(".\n")
    outcome, _ = sandbox._run_node_once(root, target, 30)
    assert calls == [False, True] and outcome is sandbox.RunOutcome.FAILED
    command = sandbox._build_then("/n/node-v18/bin/node", ["jest.js"])
    assert command[:2] == ["sh", "-c"] and 'npm-cli.js" run build' in command[2]
    assert command[3:] == ["/n/node-v18/bin/node", "jest.js"]
    two = sandbox._build_then("/n/node-v18/bin/node", ["jest.js"], ["../form-core", "."])
    assert "(cd ../form-core && " in two[2] and "(cd . && " in two[2]
    assert two[2].index("form-core") < two[2].index("(cd . &&")


def test_workspace_packages_a_test_needs_built_first(tmp_path):
    # TanStack Form: react-form's tests load @tanstack/form-core by name, built only on demand.
    root = _package(tmp_path / "form", {"workspaces": ["packages/*"]})
    unbuilt = {"main": "dist/index.js", "scripts": {"build": "vite build"}}
    _package(root / "packages" / "store", {"name": "@t/store", **unbuilt})
    _package(
        root / "packages" / "core",
        {"name": "@t/core", **unbuilt, "dependencies": {"@t/store": "workspace:*"}},
    )
    built = _package(
        root / "packages" / "util", {"name": "@t/util", "main": "i.js", "scripts": {"build": "x"}}
    )
    (built / "i.js").write_text("")
    react = _package(root / "packages" / "react",
                     {"name": "@t/react", **unbuilt,
                      "peerDependencies": {"@t/core": "*"}, "devDependencies": {"@t/util": "*"}})  # fmt: skip
    assert node.sibling_builds(root, react) == [
        root / "packages" / "store",
        root / "packages" / "core",
    ]
    from issue_to_repro.tools import sandbox

    assert sandbox._builds(root, react) == ["../store", "../core"]
    # Run from the root, the folders are relative to it and still follow the test's own package.
    assert sandbox._builds(root, root, react) == ["packages/store", "packages/core"]


def test_a_package_that_configures_its_own_tests_runs_them(tmp_path):
    """TanStack Form: the root depends on vitest but runs each package's tests through nx, so a
    react-form test runs from packages/react-form, with its jsdom environment."""
    root = _package(tmp_path / "form", {"workspaces": ["packages/*"],
                                        "scripts": {"test": "nx run-many --target=test:lib"},
                                        "devDependencies": {"vitest": "3"}})  # fmt: skip
    react = _package(root / "packages" / "react-form",
                     {"scripts": {"test:lib": "vitest"}, "devDependencies": {"vitest": "3"}})  # fmt: skip
    (react / "vite.config.ts").write_text("export default { test: { environment: 'jsdom' } }")
    core = _package(root / "packages" / "form-core", {"devDependencies": {"vitest": "3"}})
    (core / "vite.config.ts").write_text("export default { build: {} }")
    test = react / "tests" / "issue-repro-1.test.tsx"
    assert node.test_package(root, test) == react
    assert node.owning_package(root, test) == react
    assert node.test_package(root, core / "tests" / "issue-repro-2.test.ts") == root
    # A root with its own config keeps running every test.
    (root / "vitest.workspace.ts").write_text("export default ['packages/*']")
    assert node.test_package(root, test) == root
    assert node.owning_package(root, root / "issue-repro-3.test.ts") == root


def _package(path: Path, data: dict) -> Path:
    path.mkdir(parents=True)
    (path / "package.json").write_text(json.dumps(data))
    return path


def test_older_framework_versions_from_the_ci_matrix(tmp_path):
    # jotai#1668: CI also runs the tests on React 16 and 17; the checkout has 18.
    root = _package(tmp_path / "j", {"name": "jotai"})
    _package(root / "node_modules" / "react", {"version": "18.2.0"})
    _package(root / "node_modules" / "vue", {"version": "3.4.0"})
    workflows = root / ".github" / "workflows"
    workflows.mkdir(parents=True)
    (workflows / "versions.yml").write_text(
        "jobs:\n  test:\n    strategy:\n      matrix:\n        react:\n          - 18.0.0\n"
        "          - 17.0.0\n        include:\n          - { react: 16.8.6, mode: X }\n"
        "    steps:\n      - run: yarn add -D react@${{ matrix.react }} react-dom@17.0.2\n"
        "      - run: yarn add vue@3.3 svelte@4\n"
    )
    assert node.older_ci_versions(root) == {"react": [16, 17]}
    note = node.older_versions_note(root)
    assert note is not None and "react 16, 17" in note
    (workflows / "other.yaml").write_text("env:\n  preact: [8, 10]\n")
    _package(root / "node_modules" / "preact", {"version": "10.1.0"})
    assert node.older_ci_versions(root)["preact"] == [8]
    assert node.older_ci_versions(_package(tmp_path / "none", {})) == {}
    assert node.older_versions_note(_package(tmp_path / "none2", {})) is None


def _jotai_on_react_18(tmp_path: Path, testing_library: str = "14.0.0") -> Path:
    root = _package(tmp_path / "j", {"name": "jotai"})
    _package(root / "node_modules" / "react", {"version": "18.2.0"})
    _package(root / "node_modules" / "react-dom", {"version": "18.2.0"})
    _package(root / "node_modules" / "@testing-library" / "react", {"version": testing_library})
    _package(root / "node_modules" / "@testing-library" / "dom", {"version": "9.0.0"})
    workflows = root / ".github" / "workflows"
    workflows.mkdir(parents=True)
    (workflows / "versions.yml").write_text(
        "jobs:\n  test:\n    strategy:\n      matrix:\n        react:\n          - 16.14.0\n"
        "          - 17.0.0\n          - 18.2.0\n"
    )
    return root


def test_the_older_react_the_ci_covers_is_installed_beside_the_checkout(tmp_path):
    # jotai#1668: CI runs React 16, 17 and 18. 16 needs the sources patched, so 17 is used.
    root = _jotai_on_react_18(tmp_path)
    assert node.older_target(root) == ("react", 17)
    assert node.older_specs(root, "react", 17) == [
        "react@17",
        "react-dom@17",
        "@testing-library/react@12",
    ]
    assert node.older_version(root) is None  # not installed yet

    calls: list[tuple[list[str], Path]] = []

    def fake_npm(command, env, cwd):
        calls.append((command, cwd))
        for name, version in (("react", "17.0.2"), ("react-dom", "17.0.2")):
            _package(cwd / "node_modules" / name, {"version": version})
        _package(cwd / "node_modules" / "@testing-library" / "react", {"version": "12.1.5"})

    node_env.install_older(root, fake_npm, "/bin")
    folder = root / node.OLDER_DIR / "react-17"
    assert calls and calls[0][1] == folder and "--no-save" in calls[0][0]
    older = node.older_version(root)
    assert older is not None and older.label == "React 17" and older.path == folder
    assert older.packages == ("react", "react-dom", "@testing-library/react")

    def failing_npm(command, env, cwd):
        raise subprocess.CalledProcessError(1, command)

    shutil.rmtree(folder)
    node_env.install_older(root, failing_npm, "/bin")  # best effort: nothing left behind
    assert not folder.exists() and node.older_version(root) is None
    # Testing Library 12 already supports React 17; a project without CI versions gets nothing.
    assert node.older_specs(_jotai_on_react_18(tmp_path / "t", "12.1.4"), "react", 17)[-1] == (
        "react-dom@17"
    )
    assert node.older_target(_package(tmp_path / "none", {})) is None


def test_the_run_script_swaps_in_the_older_packages_only_in_its_copy(tmp_path):
    root = _jotai_on_react_18(tmp_path)
    older = root / node.OLDER_DIR / "react-17"
    _package(older / "node_modules" / "react", {"version": "17.0.2"})
    _package(older / "node_modules" / "@testing-library" / "react", {"version": "12.1.5"})
    copy = tmp_path / "w"
    read = "node_modules/react/package.json node_modules/@testing-library/react/package.json"
    done = subprocess.run(
        ["sh", "-c", NODE_RUN_SCRIPT, "sh", "sh", "-c", f"cat {read} node_modules/@testing-library/dom/package.json"],
        env={"PATH": "/usr/bin:/bin", "W": str(copy), "CHECKOUT": str(root), "SUBDIR": ".",
             "OVERRIDE": str(older), "OVERRIDE_NAMES": "react @testing-library/react"},
        capture_output=True, text=True, check=True,
    )  # fmt: skip
    versions = [
        json.loads(part)["version"] for part in done.stdout.replace("}{", "}\n{").splitlines()
    ]
    assert versions == ["17.0.2", "12.1.5", "9.0.0"]  # Testing Library's dom stays the project's
    # The checkout itself is untouched, and its older folder is not copied.
    assert (
        json.loads((root / "node_modules" / "react" / "package.json").read_text())["version"]
        == "18.2.0"
    )
    assert (root / "node_modules" / "@testing-library" / "react").is_dir()
    assert not (copy / node.OLDER_DIR).exists()


def test_a_sibling_changed_after_its_build_is_built_again(tmp_path):
    """TanStack/form#523: a trial fix in form-core after the build; the test loaded the old dist."""
    import os

    root = _package(tmp_path / "form", {"workspaces": ["packages/*"]})
    core = _package(root / "packages" / "core", {"name": "@t/core", "main": "dist/index.js"})
    react = _package(
        root / "packages" / "react", {"name": "@t/react", "dependencies": {"@t/core": "*"}}
    )
    (core / "src").mkdir()
    source = core / "src" / "index.ts"
    source.write_text("export const a = 1;\n")
    assert node.stale_builds(root, react) == []  # never built by the sandbox

    from issue_to_repro.tools import sandbox

    sandbox._mark_built(react, ["../core"])
    marker = core / node.BUILT_MARKER
    os.utime(marker, (1_000_000, 1_000_000))
    for old in (source, core / "package.json", core / "src"):
        os.utime(old, (999_000, 999_000))
    (core / "dist").mkdir()
    (core / "dist" / "index.js").write_text("")  # build output never counts as a change
    os.utime(core / "dist" / "index.js", (2_000_000, 2_000_000))
    assert node.stale_builds(root, react) == []
    os.utime(source, (2_000_000, 2_000_000))  # the fix edits the source
    assert node.stale_builds(root, react) == [core]


def test_component_tests_get_their_own_extension(tmp_path):
    """Run 12: React Hook Form's tests are mostly .test.ts, its component tests .test.tsx."""
    _write(tmp_path, {"devDependencies": {"jest": "29"}})
    tests = tmp_path / "src" / "__tests__"
    tests.mkdir(parents=True)
    for name in ("a.test.ts", "b.test.ts", "c.test.ts", "form.test.tsx"):
        (tests / name).write_text("")
    assert node.test_extension(tmp_path) == ".test.ts"
    assert node.component_extension(tmp_path) == ".test.tsx"
    note = node.setup_note(tmp_path)
    assert "issue-repro-<issue number>.test.tsx" in note and "JSX" in note
    (tests / "form.test.tsx").unlink()
    assert node.component_extension(tmp_path) is None
    assert "JSX" not in node.setup_note(tmp_path)
