"""Keyword search over a checkout: the baseline the vector index (RAG) will be measured against."""

from collections.abc import Iterator
from pathlib import Path
from typing import Any

from .workspace import resolve_checkout

SEARCHED_SUFFIXES = {".py", ".pyi", ".md", ".rst", ".txt", ".toml", ".cfg", ".ini"} | {
    ".js", ".mjs", ".cjs", ".jsx", ".ts", ".mts", ".cts", ".tsx", ".vue", ".svelte", ".json"
}  # fmt: skip
SKIPPED_DIRS = {".git", ".venv", "venv", "node_modules", "__pycache__", ".tox", "build", "dist"} | {
    "coverage", ".next", ".nuxt", ".output", ".turbo", ".git.eval-hidden"
}  # fmt: skip


def search_code(repo_dir: str, query: str, max_results: int = 20) -> list[dict[str, Any]]:
    """Case-insensitive substring search. Returns [{"path", "line", "text"}], repo-relative."""
    if not query.strip():
        raise ValueError("query must not be empty")
    root = resolve_checkout(repo_dir)
    needle = query.lower()
    hits: list[dict[str, Any]] = []
    for path in sorted(_iter_files(root)):
        try:
            lines = path.read_text(encoding="utf-8").splitlines()
        except (UnicodeDecodeError, OSError):
            continue  # binary or unreadable file: not searchable text
        for number, text in enumerate(lines, start=1):
            if needle in text.lower():
                hits.append(
                    {"path": str(path.relative_to(root)), "line": number, "text": text.strip()}
                )
                if len(hits) >= max_results:
                    return hits
    return hits


SKIPPED_FILES = {"package-lock.json", "npm-shrinkwrap.json"}


def _iter_files(root: Path) -> Iterator[Path]:
    for path in root.rglob("*"):
        if (
            path.is_file()
            and path.suffix in SEARCHED_SUFFIXES
            and path.name not in SKIPPED_FILES
            and not SKIPPED_DIRS.intersection(path.relative_to(root).parts)
        ):
            yield path


MAX_READ_LINES = 200


def read_file(repo_dir: str, path: str, start_line: int = 1, end_line: int | None = None) -> str:
    """Return lines [start_line, end_line] of a checkout file, numbered, at most 200 lines."""
    root = resolve_checkout(repo_dir)
    target = (root / path).resolve()
    if root not in target.parents or not target.is_file():
        raise ValueError(f"{path!r} is not a file inside the checkout")
    if start_line < 1:
        raise ValueError("start_line must be >= 1")
    lines = target.read_text(encoding="utf-8", errors="replace").splitlines()
    last = min(len(lines), end_line or len(lines), start_line + MAX_READ_LINES - 1)
    numbered = [f"{n:>5}  {lines[n - 1]}" for n in range(start_line, last + 1)]
    footer = (
        []
        if last >= len(lines)
        else [f"... ({len(lines)} lines in total; read on from {last + 1})"]
    )
    return "\n".join(numbered + footer)
