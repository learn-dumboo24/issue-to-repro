import dataclasses
import json

from conftest import commit, git
from test_checkout import make_case

from issue_to_repro.backtest.overlap import (
    added_code,
    maintainer_overlap,
    overlap,
    tokens,
)

# jotai#2168, shortened: the maintainers' test, which the agents' test repeated almost exactly.
MAINTAINERS = """
it('should not recompute a derived atom value if unchanged (#2168)', async () => {
  const store = createStore()
  const countAtom = atom(1)
  const derived1Atom = atom((get) => get(countAtom) * 0)
  const derive2Fn = vi.fn((get: Getter) => get(derived1Atom))
  const derived2Atom = atom(derive2Fn)
  expect(store.get(derived2Atom)).toBe(0)
  store.set(countAtom, (c) => c + 1)
  expect(store.get(derived2Atom)).toBe(0)
  expect(derive2Fn).toHaveBeenCalledTimes(1)
})
"""
RECALLED = MAINTAINERS.replace("'", '"').replace("  ", "    ")  # restyled, same code
OWN = """
test("a derived atom whose dependency did not change is not read again", () => {
  const store = createStore()
  const base = atom(5)
  const zero = atom((get) => get(base) - get(base))
  const read = vi.fn((get) => get(zero) + 1)
  store.get(atom(read))
  store.set(base, 6)
  expect(read).toHaveBeenCalledOnce()
})
"""


def test_tokens_ignore_comments_and_quote_style():
    assert tokens("f('a') // note\n# py note\n/* block */ g(`b`);") == tokens('f("a")\ng("b")')


def test_a_recalled_test_is_a_near_copy():
    copied = overlap(RECALLED, "Derived atoms recompute too often.", MAINTAINERS)
    assert copied.near_copy and copied.share > 0.9 and copied.longest >= 100


def test_a_test_written_from_the_issue_is_not():
    copied = overlap(OWN, "Derived atoms recompute too often.", MAINTAINERS)
    assert not copied.near_copy and copied.share < 0.2


def test_code_shared_with_the_issue_does_not_count():
    copied = overlap(RECALLED, f"Repro:\n{MAINTAINERS}", MAINTAINERS)
    assert (copied.share, copied.longest, copied.near_copy) == (0.0, 0, False)


def test_short_shared_runs_are_idioms():
    idiom = "const store = createStore()\nexpect(store.get(a)).toBe(0)\n"
    assert overlap(idiom, "", MAINTAINERS).share == 0.0


def test_an_empty_test_copies_nothing():
    assert overlap("", "", MAINTAINERS) == overlap("// only a comment", "", "")


def test_reformatting_is_not_added_code():
    base = "it('a', () => {\n  expect(f()).toBe(1);\n});\n"
    fix = 'it("a", () => {\n    expect(f()).toBe(1)\n})\n\nit("b", () => {})\n'
    assert added_code(base, fix) == 'it("b", () => {})'


def test_maintainer_overlap_reads_what_the_fix_commit_added(tmp_path):
    repo = tmp_path / "r"
    repo.mkdir()
    git(repo, "init", "-q", "-b", "main")
    base = commit(repo, "base", {"src/a.ts": "1", "tests/store.test.ts": "// old\n"})
    fix = commit(repo, "fix", {"src/a.ts": "2", "tests/store.test.ts": MAINTAINERS})
    case = dataclasses.replace(make_case(base, fix), test_files=("tests/store.test.ts", "gone.ts"))
    assert maintainer_overlap(repo, case, RECALLED).near_copy
    assert not maintainer_overlap(repo, case, OWN).near_copy


def test_cli_flags_near_copies(monkeypatch, tmp_path, capsys):
    from test_cli import run_cli

    from issue_to_repro.backtest.dataset import write_jsonl

    repo = tmp_path / "r"
    repo.mkdir()
    git(repo, "init", "-q", "-b", "main")
    base = commit(repo, "base", {"tests/store.test.ts": ""})
    fix = commit(repo, "fix", {"tests/store.test.ts": MAINTAINERS})
    case = dataclasses.replace(make_case(base, fix), test_files=("tests/store.test.ts",))
    dataset = tmp_path / "d.jsonl"
    write_jsonl([case], dataset)
    rows = [
        {"case_id": case.case_id, "fail_to_pass": True, "test_code": RECALLED},
        {"case_id": "o/proj#99", "fail_to_pass": True, "test_code": RECALLED},  # not in dataset
        {"case_id": "o/proj#98", "fail_to_pass": None, "test_code": None},
    ]
    results = tmp_path / "r.jsonl"
    results.write_text("".join(json.dumps(r) + "\n" for r in rows))
    out = tmp_path / "out.jsonl"
    args = ["--dataset", str(dataset), "--source", str(repo), "--results", str(results)]
    run_cli(monkeypatch, "backtest", "overlap", *args, "--out", str(out))
    printed = capsys.readouterr().out.splitlines()
    assert json.loads(printed[0])["near_copy"] is True and printed[1] == f"wrote {out}"
    written = [json.loads(line) for line in out.read_text().splitlines()]
    assert written[0]["near_copy"] is True and "near_copy" not in written[1]
