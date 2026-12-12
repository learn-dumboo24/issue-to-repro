"""Ranked code search for agents: BM25 over a checkout's functions and classes, optionally fused
with embedding search when an embedder is given.

The index for a checkout is built on first use and kept for the process, keyed by the checkout
path and a hash of its chunk texts, so a checkout whose code changes is re-indexed. On Click,
BM25 alone put a file the real fix changed in the top 3 for 87% of issues (results/).
"""

import hashlib
from pathlib import Path
from typing import Any

from ..tools.workspace import resolve_checkout
from .benchmark import fuse
from .bm25 import BM25Index
from .chunking import chunk_checkout
from .embedding import Embedder
from .index import CodeIndex

DEFAULT_K = 8
_INDEXES: dict[tuple[str, str], tuple[CodeIndex | None, BM25Index]] = {}


def find_code(
    repo_dir: str, query: str, k: int = DEFAULT_K, embedder: Embedder | None = None
) -> list[dict[str, Any]]:
    """Top-k functions and classes for `query`: BM25, fused with embedding search if `embedder`."""
    if not query.strip():
        raise ValueError("query must not be empty")
    root = resolve_checkout(repo_dir)
    chunks = chunk_checkout(root)
    digest = hashlib.sha256("\0".join(c.text for c in chunks).encode()).hexdigest()
    key = (str(root), digest)
    if key not in _INDEXES:
        semantic = None
        if embedder is not None:
            texts = [c.text for c in chunks]
            vectors = embedder.embed(texts, "RETRIEVAL_DOCUMENT") if chunks else []
            semantic = CodeIndex(chunks, vectors, embedder)
        _INDEXES[key] = (semantic, BM25Index(chunks))
    semantic, keyword = _INDEXES[key]
    depth = max(k * 5, 50)
    ranked = keyword.search(query, depth)
    if semantic is not None:
        ranked = fuse(ranked, semantic.search(query, depth))
    hits = ranked[:k]
    return [
        {
            "path": h.chunk.path,
            "lines": f"{h.chunk.start_line}-{h.chunk.end_line}",
            "name": h.chunk.name,
            "score": round(h.score, 4),
        }
        for h in hits
    ]


def clear_cache() -> None:
    _INDEXES.clear()


def indexed_checkouts() -> list[Path]:
    return [Path(root) for root, _ in _INDEXES]
