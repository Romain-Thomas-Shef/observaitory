"""The search files (spec.md §9)."""

import json
from pathlib import Path

import pytest

from pipeline import search
from pipeline.config import load_sources
from pipeline.crossmatch import match
from pipeline.records import Record
from pipeline.search import Files, build_search, fold, index, key_file, words
from pipeline.store import save_run, write_snapshot
from pipeline.tests.factory import record, utc

SOURCES = """
example:
  name: Example
  adapter: example
  field: astronomy
  homepage: https://example.org
  enabled: true
other:
  name: Other
  adapter: other
  field: mathematics
  homepage: https://example.org
  enabled: true
"""


def at(source: str, source_id: str, **changes: object) -> Record:
    return record(
        source_id, record_id=f"{source}:{source_id}", source=source, source_id=source_id, **changes
    )


def sources(tmp_path: Path, text: str = SOURCES) -> dict:
    (tmp_path / "sources.yaml").write_text(text)
    return load_sources(tmp_path / "sources.yaml")


def ids(deltas: list[int]) -> list[int]:
    out, last = [], 0
    for d in deltas:
        last += d
        out.append(last)
    return out


def lookup(files: Files, word: str) -> list[int]:
    """The records with exactly `word`, as the page reads them."""
    meta = files.files["meta.json"]
    prefix = word[:2]
    part = word[:3] if prefix in meta["split"] and len(word) > 2 else prefix
    return ids(files.files.get(f"words/{search.file_name(part)}.json", {}).get(word, []))


def test_words_fold_accents_and_drop_short_and_common_words() -> None:
    assert fold("Erdős–Szemerédi") == "erdos–szemeredi"
    assert fold("Łukasiewicz Straße") == "lukasiewicz strasse"
    assert fold("Sum-free sets in 𝔽₂ⁿ and ℝ³") == "sum-free sets in f2n and r3"
    assert words("On the sum-free sets of Erdős, a 2-colouring of ℕ") == [
        "sum",
        "free",
        "sets",
        "erdos",
        "colouring",
    ]


def test_key_files_are_stable() -> None:
    # The page computes the same FNV-1a hash (site/src/lib/search.ts).
    assert key_file("oeis:a393858") == key_file("oeis:a393858")
    assert len(key_file("erdos:548")) == 2
    assert key_file("") == f"{0x811C9DC5 % 256:02x}"


def test_records_are_numbered_newest_first_and_dated_by_day(tmp_path: Path) -> None:
    records = [
        at("example", "old", title="Old comet", published_at=utc(1)),
        at("example", "new", title="New comet", published_at=utc(3)),
        at("other", "mid", title="A sum-free set", published_at=utc(2), field="mathematics"),
        at("other", "later", title="Not yet", published_at=utc(5), field="mathematics"),
    ]
    files = index(sources(tmp_path), records, [], utc(4).date())
    rows = files.files["records/0.json"]
    assert [row[0] for row in rows] == ["New comet", "A sum-free set", "Old comet"]
    assert rows[0][1] == "https://example.org/new"
    facets = files.files["facets.json"]
    assert facets["days"] == [["2026-01-03", 0], ["2026-01-02", 1], ["2026-01-01", 2]]
    assert facets["source"] == "010"
    assert lookup(files, "comet") == [0, 2]
    assert files.files["meta.json"]["count"] == 3


def test_withdrawn_records_are_not_searched(tmp_path: Path) -> None:
    gone = at("example", "gone", status="withdrawn", withdrawn_at=utc(2))
    files = index(sources(tmp_path), [gone, at("example", "kept")], [], utc(4).date())
    assert [row[0] for row in files.files["records/0.json"]] == ["kept"]


def test_declared_ai_and_subfield_are_searched_but_not_unnamed_ai(tmp_path: Path) -> None:
    records = [
        at(
            "example",
            "a",
            subfield="Exoplanets",
            ai_models=["Claude Opus 4.7"],
            published_at=utc(2),
        ),
        at("example", "b", ai_models=["AI, not named", "Other AI"]),
    ]
    files = index(sources(tmp_path), records, [], utc(4).date())
    assert lookup(files, "opus") == [0]
    assert lookup(files, "exoplanets") == [0]
    assert lookup(files, "named") == []
    assert lookup(files, "ai") == []


def test_identifiers_find_every_record_of_a_problem(tmp_path: Path) -> None:
    records = [
        at(
            "example",
            "a",
            identifiers=["OEIS: A393858"],
            field="mathematics",
            published_at=utc(3),
        ),
        at(
            "other",
            "b",
            title="A393858 has a closed form",
            field="mathematics",
            published_at=utc(2),
        ),
        at("other", "c", title="Unrelated", field="mathematics"),
    ]
    files = index(sources(tmp_path), records, match(records), utc(4).date())
    group = files.files[f"keys/{key_file('oeis:a393858')}.json"]
    assert ids(group["oeis:a393858"]) == [0, 1]
    assert "oeis" in files.files["meta.json"]["namespaces"]


def test_a_platforms_own_numbers_are_searched(tmp_path: Path) -> None:
    tracked = sources(tmp_path, SOURCES.replace("other:", "hexagon:"))
    records = [
        at("hexagon", "2612.00231", title="Sums", published_at=utc(3)),
        at("example", "sums-in-words", title="Other sums", published_at=utc(2)),
    ]
    files = index(tracked, records, match(records), utc(4).date())
    assert files.files[f"keys/{key_file('hex:2612.00231')}.json"] == {"hex:2612.00231": [0]}
    # A name in words is found by the words of its title.
    assert files.files["meta.json"]["namespaces"] == ["hex"]


def test_follow_ups_fold_under_the_result_at_the_top_of_their_chain(tmp_path: Path) -> None:
    records = [
        at("example", "proof", title="Sum-free sets"),
        at("example", "s1", kind="follow_up", parent_id="example:proof", published_at=utc(2)),
        at("example", "s2", kind="follow_up", parent_id="example:s1", published_at=utc(3)),
        at("example", "orphan", kind="follow_up", parent_id="example:gone", published_at=utc(3)),
    ]
    files = index(sources(tmp_path), records, [], utc(4).date())
    order = [row[1].rsplit("/", 1)[1] for row in files.files["records/0.json"]]
    proof = order.index("proof")
    facets = files.files["facets.json"]
    assert facets["foldUnder"] == {
        str(order.index("s1")): proof,
        str(order.index("s2")): proof,
    }
    assert facets["kind"][order.index("orphan")] == "f"
    # A lone step towards a version with no result has nothing to fold with.
    assert facets["steps"] == []


def test_steps_towards_a_version_without_a_result_are_listed_together(tmp_path: Path) -> None:
    def step(name: str, parent: str, day: int) -> Record:
        return at("example", name, kind="follow_up", parent_id=parent, published_at=utc(day))

    records = [
        step("a1", "example:Erdos7.lower", 1),
        step("a2", "example:a1", 3),
        step("a3", "example:Erdos7.lower", 2),
        step("b1", "example:Erdos9", 2),
    ]
    files = index(sources(tmp_path), records, [], utc(4).date())
    order = [row[1].rsplit("/", 1)[1] for row in files.files["records/0.json"]]
    facets = files.files["facets.json"]
    assert facets["foldUnder"] == {}
    [[name, deltas]] = facets["steps"]
    assert name == "Erdos7.lower"
    assert [order[i] for i in ids(deltas)] == ["a2", "a3", "a1"]


def test_large_groups_of_words_are_split_by_their_third_letter(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(search, "SPLIT_OVER", 20)
    records = [
        at("example", "a", title="co cobalt", published_at=utc(2)),
        at("example", "b", title="comet code"),
    ]
    files = index(sources(tmp_path), records, [], utc(4).date())
    assert files.files["meta.json"]["split"] == {"co": ["b", "d", "m"]}
    assert "words/co.json" in files.files and "words/com.json" in files.files
    assert lookup(files, "comet") == [1]
    assert lookup(files, "co") == [0]


def test_unusual_characters_make_safe_file_names() -> None:
    assert search.file_name("αβ") == "~3b1~3b2"
    assert search.file_name("a2") == "a2"


def test_writing_keeps_files_in_place_and_removes_old_ones(tmp_path: Path) -> None:
    out = tmp_path / "search"
    Files({"meta.json": {"count": 1}, "words/ab.json": {}}).write(out)
    Files({"meta.json": {"count": 2}}).write(out)
    assert json.loads((out / "meta.json").read_text()) == {"count": 2}
    assert not (out / "words/ab.json").exists()


def test_a_file_left_with_other_capitals_is_replaced(tmp_path: Path) -> None:
    # On a Mac both names are the same file, which must not be removed once written.
    out = tmp_path / "search"
    Files({"words/Op.json": {}}).write(out)
    Files({"words/op.json": {"opus": [1]}}).write(out)
    assert [p.name for p in (out / "words").iterdir()] == ["op.json"]


def test_file_names_differ_by_more_than_capitals(tmp_path: Path) -> None:
    records = [
        at("example", "a", title="Opus and 𝕆ption"),
        at("example", "b", title="F2 and 𝔽₂"),
    ]
    names = index(sources(tmp_path), records, [], utc(4).date()).files
    assert len({name.lower() for name in names}) == len(names)
    assert "words/f2.json" in names and "words/F2.json" not in names


def test_build_search_reads_the_stored_records_of_enabled_sources(tmp_path: Path) -> None:
    disabled = SOURCES.rpartition("enabled: true")
    config = sources(tmp_path, disabled[0] + "enabled: false" + disabled[2])
    write_snapshot(tmp_path, "example", [record("a", title="Comet")], utc(5))
    write_snapshot(tmp_path, "other", [at("other", "b", title="Comet")], utc(5))
    save_run(tmp_path, "example", utc(5))
    save_run(tmp_path, "other", utc(5))
    out = tmp_path / "out"
    assert build_search(tmp_path, config, out) == 1
    meta = json.loads((out / "meta.json").read_text())
    assert [s["key"] for s in meta["sources"]] == ["example"]
    assert meta["until"] == "2026-01-04"
    observations = sorted(p.relative_to(tmp_path).as_posix() for p in tmp_path.rglob("*.json"))
    assert {"erdos/board.json", "oeis/strip.json", "sky/sky.json"} <= set(observations)
    assert {"pages/overview.json", "pages/sources/example.json"} <= set(observations)
    assert "pages/sources/other.json" not in observations
    assert build_search(tmp_path / "empty", config, out) == 0
    assert not (tmp_path / "sky" / "sky.json").exists()
    assert not (tmp_path / "pages" / "overview.json").exists()


def test_copies_of_a_work_fold_under_its_first_posting(tmp_path: Path) -> None:
    same = {"identifiers": ["doi: 10.1234/abc", "OEIS: A000001"], "field": "mathematics"}
    records = [
        at("other", "copy", published_at=utc(3), **same),
        at("example", "first", published_at=utc(1), **same),
    ]
    files = index(sources(tmp_path), records, match(records), utc(4).date())
    rows = files.files["records/0.json"]
    assert [row[1] for row in rows] == ["https://example.org/copy", "https://example.org/first"]
    facets = files.files["facets.json"]
    assert facets["copyOf"] == {"0": 1}
    # The first posting links its copy.
    assert rows[1][3] == [[1, "https://example.org/copy"]]
    assert rows[0][3] == []


def test_the_first_posting_of_a_day_is_the_earliest_by_time(tmp_path: Path) -> None:
    same = {"identifiers": ["doi: 10.1234/abc"], "field": "mathematics"}
    records = [
        at("example", "morning", published_at=utc(3, 9), **same),
        at("other", "afternoon", published_at=utc(3, 18), **same),
    ]
    files = index(sources(tmp_path), records, match(records), utc(4).date())
    assert [row[0] for row in files.files["records/0.json"]] == ["afternoon", "morning"]
    assert files.files["facets.json"]["copyOf"] == {"0": 1}


def test_the_data_is_chosen_as_the_site_chooses_it(tmp_path: Path) -> None:
    assert search.data_kind(None, tmp_path) == "example"
    assert search.data_kind("local", tmp_path) == "local"
    (tmp_path / "data").mkdir()
    (tmp_path / "data" / "runs.json").write_text("{}")
    assert search.data_kind(None, tmp_path) == "official"
    assert search.data_kind("official", tmp_path) == "official"
    assert search.data_kind("example", tmp_path) == "example"


def test_example_data_leaves_no_search_files(tmp_path: Path) -> None:
    out = tmp_path / "search"
    Files({"meta.json": {"count": 1}}).write(out)
    assert search.main(["--data", "example", "--out", str(out)]) == 0
    assert not list(out.rglob("*.json"))


def test_no_records_leave_no_search_files(tmp_path: Path) -> None:
    out = tmp_path / "search"
    Files({"meta.json": {"count": 1}}).write(out)
    assert build_search(tmp_path / "empty", sources(tmp_path), out) == 0
    assert not (out / "meta.json").exists()


def test_each_area_has_a_file_with_the_records_its_tile_counts(tmp_path: Path) -> None:
    from pipeline import areas

    records = [
        at("hexagon", "h1", identifiers=["subject: math.NT"], published_at=utc(1)),
        at("lefttosolve", "l1", subjects=["Number Theory", "PDEs"], published_at=utc(2)),
        at("hexagon", "h2", identifiers=["subject: cs.CC"], published_at=utc(3)),
    ]
    platforms = "".join(
        f"{key}:\n  name: {key}\n  adapter: {key}\n  field: mathematics\n"
        "  homepage: https://example.org\n  enabled: true\n"
        for key in ("hexagon", "lefttosolve")
    )
    src = sources(tmp_path, platforms)
    by_area = areas.build(src, records, [], utc(4).date(), areas.default())
    files = index(src, records, [], utc(4).date(), by_area)
    # Numbered newest first: h2 is 0, l1 is 1, h1 is 2.
    assert files.files["areas/math.nt.json"] == [1, 1]
    assert files.files["areas/math.ap.json"] == [1]
    assert files.files["areas/cs.cc.json"] == [0]
    assert {"key": "math.NT", "name": "Number theory"} in files.files["meta.json"]["areas"]
    assert len(files.files["meta.json"]["areas"]) == 3
    tiles = {code: n for code, _, n, _ in by_area.files["mathematics.json"]["areas"]}
    assert tiles == {"math.NT": 2, "math.AP": 1}
