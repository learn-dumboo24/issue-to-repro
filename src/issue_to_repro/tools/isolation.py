"""Build the command that runs a reproduction test, locally or in a locked-down container.

The docker sandbox runs the target repository's tests with:
  --network none, a non-root user (nobody), all capabilities dropped, no-new-privileges,
  a read-only root filesystem and read-only mounts, a small /tmp, memory/CPU/process limits,
  and an in-container timeout.
Nothing is installed in the container: the checkout's virtualenv is built beforehand on uv's
standalone Python (in `python_install_dir`), and both are mounted read-only at the same paths.
"""

import os
import sys
import uuid
from pathlib import Path

from ..config import Settings

NOBODY = "65534:65534"
TIMEOUT_EXIT_CODES = {124, 137}  # coreutils `timeout`: timed out / killed after --kill-after
HOST_TIMEOUT_GRACE_S = 30  # covers container start-up and image checks


def pytest_command(python: str, target: Path, options: list[str] | None = None) -> list[str]:
    return [python, "-m", "pytest", "-q", "-p", "no:cacheprovider", *(options or []), str(target)]


def checkout_python(root: Path) -> str:
    """The checkout's own interpreter if it has a .venv, else this interpreter."""
    venv_python = root / ".venv" / "bin" / "python"
    return str(venv_python) if venv_python.exists() else sys.executable


def container_name() -> str:
    return f"issue-to-repro-{uuid.uuid4().hex[:12]}"


def docker_command(
    root: Path,
    target: Path,
    settings: Settings,
    name: str,
    timeout_s: int,
    options: list[str] | None = None,
) -> list[str]:
    """`docker run` for one test run; `root` must have a .venv built on the standalone Python."""
    python_dir = str(Path(settings.python_install_dir).resolve())
    home = venv_home(root)
    if home is None or not (home == python_dir or home.startswith(python_dir + os.sep)):
        raise ValueError(
            f"{root} has no virtualenv built on the standalone Python in {python_dir}; "
            "prepare the checkout with SANDBOX=docker"
        )
    inner = pytest_command(str(root / ".venv" / "bin" / "python"), target, options)
    return [
        "docker",
        "run",
        "--rm",
        "--name",
        name,
        "--network",
        "none",
        "--user",
        NOBODY,
        "--cap-drop",
        "ALL",
        "--security-opt",
        "no-new-privileges",
        "--read-only",
        "--tmpfs",
        "/tmp:size=64m",
        "--memory",
        settings.sandbox_memory,
        "--cpus",
        settings.sandbox_cpus,
        "--pids-limit",
        str(settings.sandbox_pids),
        "-e",
        "PYTHONDONTWRITEBYTECODE=1",
        "-v",
        f"{python_dir}:{python_dir}:ro",
        "-v",
        f"{root}:{root}:ro",
        "-w",
        str(root),
        settings.sandbox_image,
        "timeout",
        "--kill-after=5",
        str(timeout_s),
        *inner,
    ]


NODE_MARKER = ".issue-repro-node"  # written by the checkout's setup: the node binary it used
# Written by the setup when the package's own entry file (package.json main or module) is missing
# and it has a build script: a test that imports the package the way users do needs that build.
BUILD_MARKER = ".issue-repro-build"
NODE_TMPFS = "/tmp:size=512m"
# Node tools write caches next to the project (node_modules/.vite, a bundled config beside
# vitest.config.ts), so the test runs in a writable copy in /tmp. The checkout stays a read-only
# mount; node_modules entries are linked to it, not copied.
# With OVERRIDE set (a folder holding an older framework, see node.OLDER_DIR), the packages named
# in OVERRIDE_NAMES are linked from it instead, at the root and in the test's own package; a
# linked scope folder (@testing-library) becomes a folder of links first, so only the one package
# in it changes. W is the copy's folder: /tmp/w in the container, a temporary folder otherwise.
NODE_RUN_SCRIPT = (
    'set -u; w="${W:-/tmp/w}"; mkdir -p "$w/node_modules"; '
    '(cd "$CHECKOUT" && tar --exclude=./node_modules --exclude=./.git '
    '--exclude=./.issue-repro-older -cf - .) | tar -C "$w" -xf -; '
    'for e in "$CHECKOUT"/node_modules/* "$CHECKOUT"/node_modules/.[!.]*; do '
    'case "$e" in */.vite|*/.vite-temp|*/.cache) continue;; esac; '
    '[ -e "$e" ] && ln -s "$e" "$w/node_modules/"; done; '
    'if [ -n "${OVERRIDE:-}" ]; then '
    'for d in "$w/node_modules" "$w/${SUBDIR:-.}/node_modules"; do [ -d "$d" ] || continue; '
    "for n in $OVERRIDE_NAMES; do "
    'case "$n" in @*/*) s="$d/${n%%/*}"; if [ -L "$s" ]; then t=$(readlink -f "$s"); '
    'rm "$s"; mkdir "$s"; for c in "$t"/*; do ln -s "$c" "$s/"; done; fi;; esac; '
    'if [ -e "$d/$n" ] || [ -L "$d/$n" ]; then rm -rf "${d:?}/${n:?}"; '
    'ln -s "$OVERRIDE/node_modules/$n" "$d/$n"; fi; done; done; fi; '
    'cd "$w/${SUBDIR:-.}" && exec "$@"'
)


def node_binary(root: Path) -> str:
    """The node the checkout was set up with, or `node` from PATH."""
    marker = root / NODE_MARKER
    if marker.is_file():
        return marker.read_text(encoding="utf-8").strip()
    return "node"


def node_docker_command(
    root: Path,
    inner: list[str],
    settings: Settings,
    name: str,
    timeout_s: int,
    subdir: str = ".",
    env: dict[str, str] | None = None,
) -> list[str]:
    """`docker run` for a Node test: `inner` runs in a writable copy of the checkout in /tmp,
    from `subdir` (a workspace package of a monorepo, or the checkout itself), with `env` (such
    as the project's time zone) set."""
    node_dir = str(Path(settings.node_install_dir).resolve())
    node = node_binary(root)
    if not (node == node_dir or node.startswith(node_dir + os.sep)):
        raise ValueError(
            f"{root} was not set up with a standalone node in {node_dir}; "
            "prepare the checkout with SANDBOX=docker"
        )
    return [
        "docker",
        "run",
        "--rm",
        "--name",
        name,
        "--network",
        "none",
        "--user",
        NOBODY,
        "--cap-drop",
        "ALL",
        "--security-opt",
        "no-new-privileges",
        "--read-only",
        "--tmpfs",
        NODE_TMPFS,
        "--memory",
        settings.sandbox_memory,
        "--cpus",
        settings.sandbox_cpus,
        "--pids-limit",
        str(settings.sandbox_pids),
        "-e",
        "HOME=/tmp",
        "-e",
        f"CHECKOUT={root}",
        "-e",
        f"SUBDIR={subdir}",
        *[arg for key, value in sorted((env or {}).items()) for arg in ("-e", f"{key}={value}")],
        "-v",
        f"{node_dir}:{node_dir}:ro",
        "-v",
        f"{root}:{root}:ro",
        "-w",
        "/tmp",
        settings.sandbox_image,
        "timeout",
        "--kill-after=5",
        str(timeout_s),
        "sh",
        "-c",
        NODE_RUN_SCRIPT,
        "sh",
        *inner,
    ]


def venv_home(root: Path) -> str | None:
    """The `home` directory recorded in the checkout's pyvenv.cfg, resolved."""
    cfg = root / ".venv" / "pyvenv.cfg"
    if not cfg.is_file():
        return None
    for line in cfg.read_text(encoding="utf-8").splitlines():
        key, _, value = line.partition("=")
        if key.strip() == "home":
            return str(Path(value.strip()).resolve())
    return None
