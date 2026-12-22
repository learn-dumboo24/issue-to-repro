"""Set up a JavaScript or TypeScript checkout: a Node.js of its era and its locked dependencies.

Node comes from the official release tarballs, unpacked into `node_install_dir`, which the docker
sandbox mounts read-only. Dependencies install with the project's own package manager from its
lockfile, so they are the versions the code was written against; without a lockfile, npm installs
what was published before the commit. Install scripts are not run: the code under test runs only
in the sandbox.
"""

import json
import os
import re
import shutil
import subprocess
import tarfile
import tempfile
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from ..config import get_settings
from ..tools.isolation import BUILD_MARKER, NODE_MARKER
from ..tools.node import (
    OLDER_DIR,
    entry_needs_build,
    framework,
    framework_entry,
    older_specs,
    older_target,
    package_json,
    project_framework,
    workspace_packages,
)

# Node LTS lines and the day each became LTS. Code is run on the newest line that was LTS when it
# was written: newer majors break old toolchains (OpenSSL 3 in 17, for instance).
NODE_LTS = [
    ("12.22.12", "2019-10-21"),
    ("14.21.3", "2020-10-27"),
    ("16.20.2", "2021-10-26"),
    ("18.20.8", "2022-10-25"),
    ("20.20.2", "2023-10-24"),
    ("22.24.0", "2024-10-29"),
    ("24.24.0", "2025-10-28"),
]
DIST = "https://nodejs.org/dist"
Runner = Callable[[list[str], dict[str, str], Path], None]


# An install that stalls on the network would otherwise hold the case forever.
INSTALL_TIMEOUT_S = 900


class UnsupportedProject(ValueError):
    """The checkout uses a test runner this tool does not drive (such as node:test)."""


def run_with_env(command: list[str], env: dict[str, str], cwd: Path | None = None) -> None:
    subprocess.run(
        command,
        check=True,
        capture_output=True,
        text=True,
        env=env,
        cwd=cwd,
        timeout=INSTALL_TIMEOUT_S,
    )


def era_node(when: datetime | None) -> str:
    """The newest LTS release that was LTS at `when` (the oldest listed before that)."""
    if when is None:
        return NODE_LTS[-1][0]
    chosen = NODE_LTS[0][0]
    for version, lts_from in NODE_LTS:
        if when >= datetime.fromisoformat(lts_from).replace(tzinfo=UTC):
            chosen = version
    return chosen


def pinned_major(root: Path) -> int | None:
    """A major version the project pins in .nvmrc or .node-version, if it is a plain number."""
    for name in (".nvmrc", ".node-version"):
        path = root / name
        if path.is_file():
            match = re.match(r"\s*v?(\d+)", path.read_text(encoding="utf-8"))
            if match:
                return int(match.group(1))
    return None


def required_major(root: Path) -> int | None:
    """The lowest major the project accepts, from devEngines.runtime or engines.node ("^24",
    ">=20.11", "24.x"); None when it sets no lower bound."""
    data = package_json(root)
    runtime = (data.get("devEngines") or {}).get("runtime") or {}
    candidates = [runtime.get("version") if isinstance(runtime, dict) else None]
    candidates.append((data.get("engines") or {}).get("node"))
    majors = []
    for spec in candidates:
        match = re.match(r"\s*(?:\^|~|>=|>)?\s*v?(\d+)", str(spec or ""))
        if spec and match:
            majors.append(int(match.group(1)))
    return max(majors) if majors else None


def major_of(version: str) -> int:
    return int(version.split(".")[0])


def release_index(install_dir: str | None = None) -> list[dict[str, Any]]:
    """Node's release list (version and date of every release), cached beside the installs."""
    root = Path(install_dir or get_settings().node_install_dir).resolve()
    cached = root / "index.json"
    if not cached.is_file():
        root.mkdir(parents=True, exist_ok=True)
        done = subprocess.run(
            ["curl", "-fsSL", f"{DIST}/index.json"], check=True, capture_output=True, text=True
        )
        cached.write_text(done.stdout, encoding="utf-8")
    data = json.loads(cached.read_text(encoding="utf-8"))
    return data if isinstance(data, list) else []


def era_patch(version: str, when: datetime | None) -> str:
    """The newest release of `version`'s major out by `when`, else `version`.

    Old lockfiles pin tools that break on later patch releases of the same major: Babel 7.8 from
    January 2020 fails on Node 12.17+, which started enforcing package exports."""
    if when is None:
        return version
    try:
        releases = release_index()
    except (OSError, ValueError, subprocess.CalledProcessError):
        return version
    major = major_of(version)
    out_by_then = [
        str(r["version"]).lstrip("v")
        for r in releases
        if isinstance(r, dict)
        and str(r.get("version", "")).startswith(f"v{major}.")
        and str(r.get("date", "9999")) <= when.date().isoformat()
    ]
    if not out_by_then:
        return version
    return max(out_by_then, key=lambda v: tuple(int(x) for x in v.split(".")))


def node_version(root: Path, when: datetime | None) -> str:
    """The project's pinned major if it pins one; else the code's era, raised to the lowest major
    the project accepts."""
    major = pinned_major(root)
    if major is not None:
        for version, _ in NODE_LTS:
            if major_of(version) == major:
                return version
    chosen = era_node(when)
    needed = required_major(root)
    if needed is not None and major_of(chosen) < needed:
        newer = [v for v, _ in NODE_LTS if major_of(v) >= needed]
        return newer[0] if newer else NODE_LTS[-1][0]
    return era_patch(chosen, when)


def standalone_node(version: str, install_dir: str | None = None) -> Path:
    """Download (if needed) and return the official Node.js `version` for linux-x64."""
    root = Path(install_dir or get_settings().node_install_dir).resolve()
    name = f"node-v{version}-linux-x64"
    binary = root / name / "bin" / "node"
    if binary.is_file():
        return binary
    root.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=root) as tmp:
        archive = Path(tmp) / f"{name}.tar.xz"
        subprocess.run(
            ["curl", "-fsSL", "-o", str(archive), f"{DIST}/v{version}/{name}.tar.xz"],
            check=True,
            capture_output=True,
            text=True,
        )
        with tarfile.open(archive) as tar:
            tar.extractall(tmp, filter="tar")
        try:
            shutil.move(str(Path(tmp) / name), str(root / name))
        except shutil.Error:
            # Another prepare running at the same time put the same release there first.
            if not binary.is_file():
                raise
    return binary


PNPM_FOR_LOCKFILE = {"5.3": "6", "5.4": "7", "6.0": "8", "6.1": "8", "7.0": "9", "9.0": "9"}


def pinned_manager(root: Path) -> tuple[str, str] | None:
    """(name, version) from package.json's packageManager field, e.g. ("pnpm", "8.15.1"), or
    from devEngines.packageManager."""
    data = package_json(root)
    match = re.match(r"(pnpm|yarn|npm)@(\d[\w.-]*)", str(data.get("packageManager") or ""))
    if match:
        return match.group(1), match.group(2)
    dev = (data.get("devEngines") or {}).get("packageManager")
    if isinstance(dev, dict) and dev.get("name") in ("pnpm", "yarn", "npm"):
        version = re.sub(r"^[\^~>=v\s]+", "", str(dev.get("version") or "")) or "latest"
        return str(dev["name"]), version
    return None


def pnpm_version(root: Path) -> str:
    pinned = pinned_manager(root)
    if pinned and pinned[0] == "pnpm":
        return pinned[1]
    lock = (root / "pnpm-lock.yaml").read_text(encoding="utf-8")[:200]
    match = re.search(r"lockfileVersion:\s*'?([\d.]+)", lock)
    return PNPM_FOR_LOCKFILE.get(match.group(1) if match else "", "9")


def npx(package: str, binary: str, old_npm: bool = False) -> list[str]:
    """Run `binary` from `package` without installing it globally. npm 6 (Node 14) has no --yes
    and installs without asking; newer npm needs --yes not to prompt."""
    return ["npx", *([] if old_npm else ["--yes"]), "-p", package, binary]


def install_command(
    root: Path, before: str | None, old_npm: bool = False
) -> tuple[list[str], dict[str, str]]:
    """The install command for the project's package manager, and extra environment for it.

    pnpm and yarn run through npx at the version the project pins (npm honours the machine's
    proxy and certificate settings, which corepack in older Node does not)."""
    pinned = pinned_manager(root)
    env = {"CI": "true", "npm_config_update_notifier": "false"}
    if (pinned and pinned[0] == "pnpm") or (root / "pnpm-lock.yaml").exists():
        pnpm = f"pnpm@{pnpm_version(root)}"
        return [
            *npx(pnpm, "pnpm", old_npm),
            "install",
            "--frozen-lockfile",
            "--ignore-scripts",
            # Hoisted like npm: older test runners look for their peers (vite) at the top level.
            "--shamefully-hoist",
        ], env
    if (pinned and pinned[0] == "yarn") or (root / "yarn.lock").exists():
        env |= {"YARN_NODE_LINKER": "node-modules", "YARN_ENABLE_SCRIPTS": "0"}
        rc = root / ".yarnrc.yml"
        yarn_path = (
            re.search(r"^yarnPath:\s*(\S+)", rc.read_text(encoding="utf-8"), re.MULTILINE)
            if rc.exists()
            else None
        )
        if yarn_path:  # Yarn 2+ committed to the repository
            return ["node", yarn_path.group(1), "install"], env
        if pinned and pinned[0] == "yarn" and not pinned[1].startswith("1."):
            yarn = f"@yarnpkg/cli-dist@{pinned[1]}"
            return [*npx(yarn, "yarn", old_npm), "install"], env
        yarn1 = npx("yarn@1", "yarn", old_npm)
        return [*yarn1, "install", "--frozen-lockfile", "--ignore-scripts"], env
    flags = ["--ignore-scripts", "--no-audit", "--no-fund"]
    if (root / "package-lock.json").exists() or (root / "npm-shrinkwrap.json").exists():
        return ["npm", "ci", *flags], env
    return ["npm", "install", *flags, *([f"--before={before}"] if before else [])], env


# pnpm settings that make pnpm ignore a packageManager pin for another tool (zod's main pins
# "nub", and pnpm then refuses: "This project is configured to use nub").
PNPM_ENV = {
    "npm_config_package_manager_strict": "false",
    "npm_config_manage_package_manager_versions": "false",
}
# Lockfile 9.0 is written by pnpm 9, 10 and 11, which disagree on workspace settings (Preact
# Signals' overrides and patchedDependencies install only with pnpm 11). Tried in this order.
PNPM_FOR_LOCKFILE_9 = ("9", "10", "11")


def install_commands(
    root: Path, before: str | None, old_npm: bool = False
) -> list[tuple[list[str], dict[str, str]]]:
    """install_command, then the fallbacks tried in turn when it fails: for a pnpm lockfile 9.0
    with no pin, the newer pnpm majors, then an install that may update the lockfile."""
    command, env = install_command(root, before, old_npm)
    if "pnpm" not in " ".join(command[:4]):
        return [(command, env)]
    env = env | PNPM_ENV
    commands = [(command, env)]
    pinned = pinned_manager(root)
    lock = (
        (root / "pnpm-lock.yaml").read_text(encoding="utf-8")[:200]
        if (root / "pnpm-lock.yaml").exists()
        else ""
    )
    if not (pinned and pinned[0] == "pnpm") and re.search(r"lockfileVersion:\s*'?9\.0", lock):
        for version in PNPM_FOR_LOCKFILE_9:
            if version != pnpm_version(root):
                pnpm = f"pnpm@{version}"
                commands.append(
                    ([*npx(pnpm, "pnpm", old_npm), *command[command.index("install") :]], env)
                )
    # Last: a lockfile no pnpm accepts as it is (zod's main, written by nub).
    unfrozen = [c if c != "--frozen-lockfile" else "--no-frozen-lockfile" for c in command]
    commands.append((unfrozen, env))
    return commands


def pnpm_workspace_from_package_json(root: Path) -> None:
    """pnpm reads workspaces only from pnpm-workspace.yaml; a project that lists them in
    package.json (zod's main) gets that file, so its lockfile's links resolve."""
    if not (root / "pnpm-lock.yaml").exists() or (root / "pnpm-workspace.yaml").exists():
        return
    workspaces = package_json(root).get("workspaces")
    if isinstance(workspaces, dict):
        workspaces = workspaces.get("packages")
    if not isinstance(workspaces, list) or not workspaces:
        return
    lines = ["packages:", *(f"  - {json.dumps(str(w))}" for w in workspaces)]
    (root / "pnpm-workspace.yaml").write_text("\n".join(lines) + "\n", encoding="utf-8")


def install_node_env(
    root: Path, when: datetime | None, run: Runner = run_with_env, node: Path | None = None
) -> Path:
    """Install the checkout's dependencies with a Node of its era; returns the node used."""
    node = node or standalone_node(node_version(root, when))
    major = re.search(r"node-v(\d+)\.", str(node))
    old_npm = bool(major and int(major.group(1)) < 16)
    pnpm_workspace_from_package_json(root)
    path = f"{node.parent}{os.pathsep}{os.environ.get('PATH', '')}"
    attempts = install_commands(root, when.date().isoformat() if when else None, old_npm)
    for number, (command, extra) in enumerate(attempts, 1):
        try:
            run(command, {**os.environ, **extra, "PATH": path}, root)
            break
        except subprocess.CalledProcessError:
            if number == len(attempts):
                raise
    (root / NODE_MARKER).write_text(str(node) + "\n", encoding="utf-8")
    fw = project_framework(root)
    if fw is None:
        raise UnsupportedProject(f"{root}: no package.json in the checkout names vitest or jest")
    package = root if framework(root) else next(p for p in workspace_packages(root) if framework(p))
    framework_entry(package, fw, root)  # raises if the framework did not install
    marker = root / BUILD_MARKER
    if entry_needs_build(package):
        marker.write_text(str(package.relative_to(root)) + "\n", encoding="utf-8")
    else:
        marker.unlink(missing_ok=True)
    install_older(root, run, path)
    return node


def install_older(root: Path, run: Runner, path: str) -> None:
    """Install the oldest framework major the project's CI also runs (React 17 for jotai on React
    18) beside the checkout, so a test can run there too. Best effort: without it, the run only
    notes that the CI covers that version."""
    target = older_target(root)
    if target is None:
        return
    lib, major = target
    folder = root / OLDER_DIR / f"{lib}-{major}"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "package.json").write_text('{"private": true}\n', encoding="utf-8")
    command = ["npm", "install", "--no-save", "--no-package-lock", "--ignore-scripts",
               "--no-audit", "--no-fund", "--prefix", str(folder), *older_specs(root, lib, major)]  # fmt: skip
    try:
        run(command, {**os.environ, "PATH": path}, folder)
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired, OSError):
        shutil.rmtree(folder, ignore_errors=True)
