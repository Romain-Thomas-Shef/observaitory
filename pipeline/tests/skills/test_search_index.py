"""search_index.py reads the files that pipeline/search.py writes for the search page."""

import argparse
import json
from datetime import date
from pathlib import Path

import pytest

from pipeline import config, crossmatch, search, store
from pipeline.tests.skills.example import obslib, search_index

END = date(2026, 1, 5)


@pytest.fixture
def index(cache: Path, tmp_path: Path) -> search_index.Index:
    """The search files of the example records, served as the site would serve them."""
    sources = config.load_sources(cache / "sources.yaml")
    keys = ("skydex", "lefttosolve", "aixiv")
    records = [r for key in keys for r in store.load_state(cache / "data", key).values()]
    overrides = crossmatch.load_overrides(cache / "data" / "overrides.yaml")
    entities = crossmatch.match(records, overrides)
    files = search.index(sources, records, entities, END).files

    def fetch(url: str) -> bytes | None:
        name = url.removeprefix(search_index.BASE)
        return json.dumps(files[name]).encode() if name in files else None

    return search_index.Index(tmp_path / "site-cache", fetch=fetch)


def asked(**filters: str) -> argparse.Namespace:
    empty = dict.fromkeys(("source", "field", "area", "since", "until"))
    return argparse.Namespace(**(empty | filters))


def find(index: search_index.Index, query: str, **filters: str) -> list[str]:
    hits = index.search(query, asked(**filters))
    return [
        index.describe(rid, hits["folded"].get(rid, []))["url"].rsplit("/", 1)[1]
        for rid in hits["ids"]
    ]


def test_words_and_identifiers(index: search_index.Index) -> None:
    assert find(index, "dark comp") == ["hd-1-companion"]
    assert find(index, "erdos 1") == ["erdos-1"]
    # The aiXiv paper is a copy of the Skydex finding, so it is listed under that.
    assert find(index, "A000045") == ["hd-1-companion"]
    assert find(index, "nothing like it") == []


def test_copies_of_a_work_are_listed_once_under_the_first_posting(
    index: search_index.Index,
) -> None:
    hits = index.search("2601.00001", asked())
    assert hits["identifier"] == "arxiv:2601.00001"
    assert hits["matches"] == 2 and hits["copies"] == 1
    (first,) = hits["ids"]
    item = index.describe(first, [])
    assert item["platform"] == "skydex"
    assert item["also_posted_on"] == [
        {"platform": "aixiv", "url": "https://example.org/aixiv/2601.00002"}
    ]


def test_follow_ups_and_steps_fold(index: search_index.Index) -> None:
    hits = index.search("hd", asked())
    (rid,) = hits["ids"]
    assert index.describe(rid, hits["folded"][rid])["follow_ups_folded"] == 1
    hits = index.search("step", asked())
    (rid,) = hits["ids"]
    item = index.describe(rid, hits["folded"][rid])
    assert item["steps_folded"] == 1 and item["towards"] == "erdos-2"


def test_filters(index: search_index.Index) -> None:
    assert find(index, "", source="aixiv") == ["hd-1-companion"]
    assert find(index, "", field="astronomy", since="2026-01-05") == ["ngc-2-fade"]
    with pytest.raises(obslib.ObsError, match="unknown source"):
        find(index, "", source="nowhere")


def test_words_never_searched_leave_the_filters(index: search_index.Index) -> None:
    assert find(index, "the", source="aixiv") == ["hd-1-companion"]
    with pytest.raises(obslib.ObsError, match="never searched"):
        find(index, "the")


def test_a_new_build_replaces_the_cached_files(index: search_index.Index, tmp_path: Path) -> None:
    assert (index.folder / "facets.json").exists()
    old = index.root / "2025-12-31"
    old.mkdir()
    (old / "facets.json").write_text("{}", encoding="utf-8")
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    (elsewhere / "keep.json").write_text("{}", encoding="utf-8")
    (index.root / "2025-12-30").symlink_to(elsewhere, target_is_directory=True)
    again = search_index.Index(index.root.parent, fetch=index.fetch, refresh=True)
    assert again.folder.name == END.isoformat()
    assert not old.exists()
    assert (elsewhere / "keep.json").exists()  # a link is never followed


def test_a_changed_format_is_an_error(tmp_path: Path) -> None:
    with pytest.raises(obslib.ObsError, match="changed"):
        search_index.Index(tmp_path, fetch=lambda url: b'{"count": 1}')
    with pytest.raises(obslib.ObsError, match="until"):
        meta = {k: 1 for k in ("count", "chunk", "keyFiles", "sources", "fields")} | {
            "until": "../x"
        }
        search_index.Index(tmp_path, fetch=lambda url: json.dumps(meta).encode())


def test_urls_outside_the_search_files_are_refused() -> None:
    with pytest.raises(obslib.ObsError, match="outside"):
        search_index.fetch_file("https://example.org/data/search/meta.json")


def test_the_file_of_an_identifier_is_that_of_the_pipeline() -> None:
    for key in ["oeis:a393858", "erdos:548", "doi:10.1000/abc", "hex:2612.00231"]:
        assert search_index.key_file(key, search.KEY_FILES) == search.key_file(key)
    assert search_index.file_name("é1") == search.file_name("é1")
