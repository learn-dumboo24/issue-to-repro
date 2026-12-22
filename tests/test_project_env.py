"""Tests run the way the project's own test command runs them: its runner and config file, its
system time zone, and, for date and time tests, a second zone. From the AI-assisted review of run 10:
zod#3246 imported vitest where `npm test` runs jest, and luxon#665 passed only in UTC."""

import json
import shutil
from pathlib import Path

import pytest

from issue_to_repro.config import Settings
from issue_to_repro.tools import node
from issue_to_repro.tools.isolation import NODE_MARKER, node_docker_command
from issue_to_repro.tools.sandbox import CATCH_ALL, run_reproduction


def package(root: Path, scripts=None, deps=None, files=None) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    data = {"name": "demo", "scripts": scripts or {}, "devDependencies": deps or {}}
    (root / "package.json").write_text(json.dumps(data))
    for name, text in (files or {}).items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(text)
    return root


def test_the_test_script_picks_jest_and_its_config_over_an_installed_vitest(tmp_path):
    """zod at the time of #3246: vitest installed, but `npm test` runs ts-jest."""
    root = package(
        tmp_path / "zod",
        scripts={
            "test": "yarn test:ts-jest",
            "test:ts-jest": "npx jest --config ./configs/ts-jest.config.json",
            "test:vitest": "npx vitest --config ./configs/vitest.config.ts",
        },
        deps={"jest": "^29", "vitest": "^0.32"},
        files={"configs/ts-jest.config.json": "{}"},
    )
    assert node.test_script_chain(root) == [
        "yarn test:ts-jest",
        "npx jest --config ./configs/ts-jest.config.json",
    ]
    command = node.script_command(root)
    assert command is not None
    assert command.framework is node.Framework.JEST
    assert command.config == "./configs/ts-jest.config.json"
    assert node.framework(root) is node.Framework.JEST
    assert node.test_config(root, node.Framework.JEST) == "./configs/ts-jest.config.json"
    assert node.test_config(root, node.Framework.VITEST) is None
    args = node.test_arguments(node.Framework.JEST, "t.test.ts", "./configs/ts-jest.config.json")
    assert args[:2] == ["--config", "./configs/ts-jest.config.json"] and "--json" in args
    vitest_args = node.test_arguments(node.Framework.VITEST, "t.test.ts", "v.config.ts")
    assert vitest_args[:4] == ["run", "t.test.ts", "--config", "v.config.ts"]


def test_a_missing_config_file_or_an_unresolved_script_falls_back(tmp_path):
    missing = package(
        tmp_path / "a", scripts={"test": "jest -c nowhere.json"}, deps={"jest": "^29"}
    )
    command = node.script_command(missing)
    assert command is not None and command.config is None
    pattern = package(
        tmp_path / "b",
        scripts={"test": "pnpm run '/^test:.*/'", "test:spec": "vitest run"},
        deps={"vitest": "^1", "jest": "^29"},
    )
    assert node.script_command(pattern) is None
    assert node.framework(pattern) is node.Framework.VITEST
    # A script that runs a framework the project does not install does not win.
    stray = package(tmp_path / "c", scripts={"test": "jest"}, deps={"vitest": "^1"})
    assert node.framework(stray) is node.Framework.VITEST
    assert node.test_script_chain(package(tmp_path / "d", scripts=None)) == []
    (tmp_path / "e").mkdir()
    (tmp_path / "e" / "package.json").write_text(json.dumps({"scripts": ["x"]}))
    assert node.test_script_chain(tmp_path / "e") == []


def test_time_zones_from_the_scripts_ci_and_docker(tmp_path):
    luxon = package(
        tmp_path / "luxon",
        scripts={"test": "jest --coverage"},
        deps={"jest": "^25"},
        files={
            "scripts/test": 'TZ="America/New_York" LANG=en_US.utf8 npm run test\n',
            "docker/Dockerfile": "ENV TZ=America/New_York\n",
            ".github/workflows/ci.yml": "env:\n  TZ: Europe/Paris\n  OTHER: ${{ matrix.tz }}\n",
        },
    )
    assert node.project_time_zones(luxon) == ["America/New_York", "Europe/Paris"]
    assert node.project_zone(luxon) == "America/New_York"
    assert node.extra_zones(luxon, "America/New_York") == ["Europe/Paris", "UTC"]

    dayjs = package(
        tmp_path / "dayjs",
        scripts={
            "test": "TZ=Pacific/Auckland npm run test-tz && TZ=Europe/London npm run test-tz "
            "&& jest",
            "test-tz": "jest test/timezone.test --coverage=false",
        },
        deps={"jest": "^24"},
    )
    assert node.project_zone(dayjs) is None  # the full suite runs in the system's zone
    assert node.extra_zones(dayjs, None) == ["Pacific/Auckland", "Europe/London"]

    pinned = package(
        tmp_path / "pinned", scripts={"test": "TZ=Asia/Tokyo vitest run"}, deps={"vitest": "^1"}
    )
    assert node.project_zone(pinned) == "Asia/Tokyo"

    plain = package(tmp_path / "plain", scripts={"test": "vitest run TZ=Not/AZone"})
    assert node.project_time_zones(plain) == []
    assert node.project_zone(plain) is None
    assert node.extra_zones(plain, None) == ["America/New_York"]
    assert not node.is_time_test(plain, "expect(sum(1, 2)).toBe(3)")
    assert node.is_time_test(plain, "const d = new Date(2020, 1, 1)")
    assert node.is_time_test(luxon, "expect(1).toBe(1)")


def test_a_vitest_import_under_jest_is_flagged():
    code = 'import { test } from "vitest";\n'
    note = node.wrong_runner_note(node.Framework.JEST, code)
    assert note and "@jest/globals" in note
    assert node.wrong_runner_note(node.Framework.VITEST, code) is None
    assert (
        node.wrong_runner_note(node.Framework.JEST, 'import { test } from "@jest/globals"') is None
    )


def test_setup_note_names_the_command_and_zone(tmp_path):
    root = package(tmp_path / "p", scripts={"test": "TZ=UTC jest"}, deps={"jest": "^29"})
    note = node.setup_note(root)
    assert "`TZ=UTC jest`" in note and "time zone UTC" in note
    assert "process.env.TZ" in note


def test_the_docker_run_sets_the_project_s_time_zone(tmp_path):
    root = package(tmp_path / "p")
    binary = tmp_path / "node" / "node-v22-linux-x64" / "bin" / "node"
    (root / NODE_MARKER).write_text(str(binary) + "\n")
    settings = Settings(node_install_dir=str(tmp_path / "node"))
    command = node_docker_command(
        root, [str(binary), "x"], settings, "n", 30, env={"TZ": "America/New_York"}
    )
    assert "TZ=America/New_York" in command
    assert command[command.index("TZ=America/New_York") - 1] == "-e"
    assert "--read-only" in command and "none" in command


@pytest.mark.parametrize(
    "code",
    [
        "expect(() => A.merge(B)).toThrow()",
        "try { A.merge(B) } catch (err) { expect(err).toBeInstanceOf(Error); return }",
        "try { f() } catch { return }",
        "value instanceof Error || !value",
        "with pytest.raises(Exception):",
    ],
)
def test_catch_all_errors_are_spotted(code):
    assert CATCH_ALL.search(code)


@pytest.mark.parametrize(
    "code",
    [
        "expect(() => A.merge(B)).toThrow(/refinements/)",
        "expect(dayjs.max([])).toBe(null)",
        "with pytest.raises(ValueError):",
        "try { f() } catch (err) { expect(err.message).toMatch(/x/) }",
    ],
)
def test_specific_errors_are_not_flagged(code):
    assert not CATCH_ALL.search(code)


ZONE_RUNNER = """
const fs = require("fs");
const file = process.argv[process.argv.indexOf("--runTestsByPath") + 1];
const code = fs.readFileSync(file, "utf8");
const zone = process.env.TZ || "UTC";
const failed = code.includes("FAIL") || (code.includes("ZONED") && zone !== "UTC") ? 1 : 0;
const report = {numFailedTests: failed, numPassedTests: 1 - failed, numTotalTests: 1,
  testResults: [{status: failed ? "failed" : "passed", message: "",
    assertionResults: [{status: failed ? "failed" : "passed", fullName: "t",
      failureMessages: failed ? ["in " + zone] : []}]}]};
console.log(JSON.stringify(report));
process.exit(failed);
"""


@pytest.mark.skipif(shutil.which("node") is None, reason="needs node")
def test_a_date_test_that_depends_on_the_zone_is_flaky(workspace, monkeypatch):
    monkeypatch.delenv("TZ", raising=False)
    root = package(workspace / "js", scripts={"test": "jest"}, deps={"jest": "^29"})
    jest = root / "node_modules" / "jest"
    jest.mkdir(parents=True)
    (jest / "package.json").write_text(json.dumps({"bin": "runner.cjs"}))
    (jest / "runner.cjs").write_text(ZONE_RUNNER)
    test = "test/issue-repro-1.test.js"

    zoned = run_reproduction(str(root), test, "new Date(); // ZONED\n")
    assert zoned["verdict"] == "flaky"
    *main, other = zoned["runs"]
    assert set(main) == {"passed"} and other == "failed"
    assert "America/New_York" in zoned["note"] and "getTimezoneOffset" in zoned["note"]
    # The same outcome everywhere keeps the verdict; a test with no dates is run once per run.
    steady = run_reproduction(str(root), test, "new Date(); // FAIL\n")
    assert steady["verdict"] == "reproduced" and set(steady["runs"]) == {"failed"}
    plain = run_reproduction(str(root), test, "// ZONED, but no dates\n")
    assert plain["verdict"] == "not_reproduced" and len(plain["runs"]) == len(steady["runs"])

    caught = run_reproduction(str(root), test, "try { f() } catch (e) { return }\n// FAIL\n")
    assert "accepts any error" in caught["note"]

    wrong = run_reproduction(str(root), test, 'import { test } from "vitest";\n// FAIL\n')
    assert wrong["verdict"] == "invalid" and "@jest/globals" in wrong["last_output_tail"]

    # The project's own zone is the main one.
    (root / "package.json").write_text(
        json.dumps({"scripts": {"test": "TZ=Asia/Tokyo jest"}, "devDependencies": {"jest": "1"}})
    )
    tokyo = run_reproduction(str(root), test, "new Date(); // ZONED\n")
    assert tokyo["runs"][0] == "failed" and tokyo["runs"][-1] == "passed"
    assert tokyo["verdict"] == "flaky"
    assert "Asia/Tokyo" in tokyo["note"]


def test_node_flags_from_the_test_script(tmp_path):
    # jotai#1812: jest needs --experimental-vm-modules to load the project's ESM.
    jotai = package(
        tmp_path / "jotai",
        scripts={"test": "yarn node --experimental-vm-modules $(yarn bin jest)"},
        deps={"jest": "^29"},
    )
    assert node.node_flags(jotai) == ["--experimental-vm-modules"]
    command = node.script_command(jotai)
    assert command is not None and command.framework is node.Framework.JEST
    options = package(
        tmp_path / "o",
        scripts={"test": "cross-env NODE_OPTIONS='--max-old-space-size=4096 --no-warnings' jest"},
        deps={"jest": "^29"},
    )
    assert node.node_flags(options) == ["--max-old-space-size=4096", "--no-warnings"]
    odd = package(
        tmp_path / "x", scripts={"test": "NODE_OPTIONS='$(rm -rf ~)' node ./x.js"}, deps={}
    )
    assert node.node_flags(odd) == []  # only plain flags are passed on
    assert node.node_flags(package(tmp_path / "n", scripts={"test": "jest"}, deps={})) == []
    jest_args = node.test_arguments(node.Framework.JEST, "t.test.ts")
    assert "--no-cache" in jest_args  # zod#1246: no jest cache shared between runs
