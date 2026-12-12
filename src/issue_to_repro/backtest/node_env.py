"""Set up a JavaScript or TypeScript checkout: a Node.js of its era and its locked dependencies.

Node comes from the official release tarballs, unpacked into `node_install_dir`, which the docker
sandbox mounts read-only. Dependencies install with the project's own package manager from its
lockfile, so they are the versions the code was written against; without a lockfile, npm installs
what was published before the commit. Install scripts are not run: the code under test runs only
in the sandbox.
"""

import os
import re
import shutil
import subprocess
import tarfile
import tempfile
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

from ..config import get_settings
from ..tools.isolation import NODE_MARKER
from ..tools.node import framework, framework_entry, package_json

# Node LTS lines and the day each became LTS. Code is run on the newest line that was LTS when it
# was written: newer majors break old toolchains (OpenSSL 3 in 17, for instance).
NODE_LTS = [
    ("14.21.3", "2020-10-27"),
    ("16.20.2", "2021-10-26"),
    ("18.20.8", "2022-10-25"),
    ("20.18.1", "2023-10-24"),
    ("22.12.0", "2024-10-29"),
]
DIST = "https://nodejs.org/dist"
Runner = Callable[[list[str], dict[str, str], Path], None]


def run_with_env(command: list[str], env: dict[str, str], cwd: Path | None = None) -> None:
    subprocess.run(command, check=True, capture_output=True, text=True, env=env, cwd=cwd)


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


def node_version(root: Path, when: datetime | None) -> str:
    major = pinned_major(root)
    if major is not None:
        for version, _ in NODE_LTS:
            if int(version.split(".")[0]) == major:
                return version
    return era_node(when)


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
        shutil.move(str(Path(tmp) / name), str(root / name))
    return binary


PNPM_FOR_LOCKFILE = {"5.3": "6", "5.4": "7", "6.0": "8", "6.1": "8", "7.0": "9", "9.0": "9"}


def pinned_manager(root: Path) -> tuple[str, str] | None:
    """(name, version) from package.json's packageManager field, e.g. ("pnpm", "8.15.1")."""
    field = str(package_json(root).get("packageManager") or "")
    match = re.match(r"(pnpm|yarn|npm)@(\d[\w.-]*)", field)
    return (match.group(1), match.group(2)) if match else None


def pnpm_version(root: Path) -> str:
    pinned = pinned_manager(root)
    if pinned and pinned[0] == "pnpm":
        return pinned[1]
    lock = (root / "pnpm-lock.yaml").read_text(encoding="utf-8")[:200]
    match = re.search(r"lockfileVersion:\s*'?([\d.]+)", lock)
    return PNPM_FOR_LOCKFILE.get(match.group(1) if match else "", "9")


def install_command(root: Path, before: str | None) -> tuple[list[str], dict[str, str]]:
    """The install command for the project's package manager, and extra environment for it.

    pnpm and yarn run through npx at the version the project pins (npm honours the machine's
    proxy and certificate settings, which corepack in older Node does not)."""
    pinned = pinned_manager(root)
    env = {"CI": "true", "npm_config_update_notifier": "false"}
    if (pinned and pinned[0] == "pnpm") or (root / "pnpm-lock.yaml").exists():
        pnpm = f"pnpm@{pnpm_version(root)}"
        return ["npx", "--yes", pnpm, "install", "--frozen-lockfile", "--ignore-scripts"], env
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
            return ["npx", "--yes", "-p", yarn, "yarn", "install"], env
        return ["npx", "--yes", "yarn@1", "install", "--frozen-lockfile", "--ignore-scripts"], env
    flags = ["--ignore-scripts", "--no-audit", "--no-fund"]
    if (root / "package-lock.json").exists() or (root / "npm-shrinkwrap.json").exists():
        return ["npm", "ci", *flags], env
    return ["npm", "install", *flags, *([f"--before={before}"] if before else [])], env


def install_node_env(
    root: Path, when: datetime | None, run: Runner = run_with_env, node: Path | None = None
) -> Path:
    """Install the checkout's dependencies with a Node of its era; returns the node used."""
    node = node or standalone_node(node_version(root, when))
    command, extra = install_command(root, when.date().isoformat() if when else None)
    env = {**os.environ, **extra, "PATH": f"{node.parent}{os.pathsep}{os.environ.get('PATH', '')}"}
    run(command, env, root)
    (root / NODE_MARKER).write_text(str(node) + "\n", encoding="utf-8")
    fw = framework(root)
    if fw is None:
        raise ValueError(f"{root}: package.json names neither vitest nor jest")
    framework_entry(root, fw)  # raises if the framework did not install
    return node
