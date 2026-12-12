import pytest
from test_retrieval import SOURCE, WordEmbedder

from issue_to_repro.retrieval import search
from issue_to_repro.tools import call_tool, find_code_tool


@pytest.fixture(autouse=True)
def fresh_index_cache():
    search.clear_cache()
    yield
    search.clear_cache()


@pytest.fixture
def checkout(workspace):
    (workspace / "demo" / "fmt.py").write_text(SOURCE)
    return workspace


def test_returns_ranked_chunks_with_locations(checkout):
    hits = search.find_code(str(checkout), "write usage formatter prog", embedder=WordEmbedder())
    assert hits[0] == {
        "path": "demo/fmt.py",
        "lines": "12-13",
        "name": "Formatter.write_usage",
        "score": hits[0]["score"],
    }
    assert len(hits) <= search.DEFAULT_K


def test_index_is_built_once_and_rebuilt_when_code_changes(checkout):
    embedder = WordEmbedder()
    search.find_code(str(checkout), "add numbers", embedder=embedder)
    search.find_code(str(checkout), "write usage", embedder=embedder)
    document_calls = [c for c in embedder.calls if c[1] == "RETRIEVAL_DOCUMENT"]
    assert len(document_calls) == 1
    (checkout / "demo" / "extra.py").write_text("def extra():\n    pass\n")
    search.find_code(str(checkout), "extra", embedder=embedder)
    assert len([c for c in embedder.calls if c[1] == "RETRIEVAL_DOCUMENT"]) == 2
    assert search.indexed_checkouts() == [checkout.resolve(), checkout.resolve()]


def test_rejects_empty_queries_and_outside_paths(checkout, tmp_path_factory):
    with pytest.raises(ValueError):
        search.find_code(str(checkout), "  ", embedder=WordEmbedder())
    with pytest.raises(ValueError, match="outside the workspace"):
        search.find_code(str(tmp_path_factory.mktemp("x")), "q", embedder=WordEmbedder())


def test_find_code_works_without_an_embedder(checkout):
    ok = find_code_tool(str(checkout), "write usage formatter")
    assert ok["status"] == "ok" and ok["result"][0]["name"] == "Formatter.write_usage"
    assert find_code_tool(str(checkout), "")["status"] == "error"


def test_call_tool_dispatches_and_reports_bad_calls(checkout):
    found = call_tool("find_code", {"repo_dir": str(checkout), "query": "add numbers"})
    assert found["status"] == "ok"
    assert call_tool("rm_rf", {})["error"] == "unknown tool 'rm_rf'"
    bad = call_tool("find_code", {"repo_dir": str(checkout)})
    assert bad["status"] == "error" and bad["error"].startswith("bad arguments for find_code")
