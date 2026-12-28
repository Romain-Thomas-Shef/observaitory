"""The skill keeps its own copy of the pipeline's rules; these tests check that they agree."""

from dataclasses import asdict
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import polars as pl
import pytest

from pipeline import ai_models, build, crossmatch, search, store
from pipeline.records import SCHEMA
from pipeline.tests.skills.example import FIRST, REPOSITORY, obslib, record, utc


def test_the_columns_are_those_of_the_records() -> None:
    assert obslib.schema() == SCHEMA


@pytest.mark.parametrize("source", ["skydex", "lefttosolve", "aixiv"])
def test_the_state_is_rebuilt_as_the_store_does(
    cache: Path, manifest: dict[str, Any], source: str
) -> None:
    ours = obslib.load_state(cache, source, manifest)
    theirs = store.load_state(cache / "data", source)
    assert ours == {key: asdict(r) for key, r in theirs.items()}


def test_edits_withdrawals_runs_and_exclusions(cache: Path, manifest: dict[str, Any]) -> None:
    skydex = obslib.load_state(cache, "skydex", manifest)
    assert skydex["skydex:hd-1-companion"]["title"] == "A dark companion to HD 1, revised"
    assert "skydex:ngc-2-fade" in skydex  # the second run of a day
    aixiv = obslib.load_state(cache, "aixiv", manifest)
    assert aixiv["aixiv:2601.00003"]["status"] == "withdrawn"
    assert "aixiv:2601.00004" not in aixiv
    assert "aixiv:2601.00004" in store.load_stored(cache / "data", "aixiv")


def test_a_snapshot_without_a_later_column_reads_it_as_empty(tmp_path: Path) -> None:
    written = store.write_snapshot(tmp_path / "data", "skydex", [record("skydex:a")], utc(2))
    assert written
    old = tmp_path / "old.parquet"
    pl.read_parquet(written).drop("subjects", "object_names").write_parquet(old)
    frame = obslib.read_snapshot(old)
    assert frame.schema == SCHEMA
    assert frame["subjects"].to_list() == [None]
    assert frame["object_names"].to_list() == [[]]


def test_snapshot_names_are_read_as_the_store_does() -> None:
    assert obslib.parse_snapshot("data/snapshots/2026-01-02/skydex.parquet")[1:] == ("skydex", 1)
    assert obslib.parse_snapshot("data/snapshots/2026-01-02/skydex.3.parquet")[1:] == ("skydex", 3)
    assert obslib.parse_snapshot("data/snapshots/2026-01-02/notes.md") is None


KEYED = [
    *FIRST,
    record("hexagon:2612.00231", identifiers=["arXiv: 2612.00231v3", "doi: 10.1000/ABC"]),
    record("lefttosolve:mo-1", identifiers=["MathOverflow: 12", "arXiv: 2101.00001"]),
    record("lefttosolve:oeis", identifiers=["OEIS: A393858"], title="On A000001 and Erdős 689"),
    record("aixiv:1", identifiers=["original: https://zenodo.org/records/123"]),
    record("aixiv:2", identifiers=["original: https://skydex.org/ngc-2-fade"]),
    record("aixiv:3", identifiers=["original: https://hexagonmath.org/abs/2612.00001"]),
    record("aixiv:4", identifiers=["original: https://doi.org/10.5281/zenodo.9"]),
    record("aixiv:5", title="Erd\\H{o}s Problem \\#125, and Erdős 3 | k in 2026"),
    record("aixiv:6", title="Erdős 1999 and Erdős's problem 7"),
]


@pytest.mark.parametrize("r", KEYED, ids=lambda r: r.record_id)
def test_identifiers_are_read_as_the_crossmatch_does(r: Any) -> None:  # noqa: ANN401
    theirs = {(role, key) for role, key in crossmatch.keys(r) if not key.startswith("title:")}
    assert obslib.canonical_keys(asdict(r)) == theirs


# The cases of site/src/lib/search.test.ts, and a few more.
QUERIES = {
    "2612.00231": "arxiv:2612.00231",
    "hex:2612.00231": "hex:2612.00231",
    "HEX: 2612.00231v2": "hex:2612.00231",
    "aixiv:2611.01154": "aixiv:2611.01154",
    "clawrxiv:2603.00082": "clawrxiv:2603.00082",
    "clawxiv.2602.00111": "clawxiv:clawxiv.2602.00111",
    "ASK-2612.00016": "askully:ask-2612.00016",
    "PALOMAR-2026-12-12-000007": "palomar:palomar-2026-12-12-000007",
    "d8b5b1b2-9e1a-4c79-b241-27f1ab3ca0c7": "proofxiv:d8b5b1b2-9e1a-4c79-b241-27f1ab3ca0c7",
    "palomar": None,
    "A393858": "oeis:a393858",
    "oeis:A393858": "oeis:a393858",
    "Erdős problem #548": "erdos:548",
    "erdos 548": "erdos:548",
    "https://doi.org/10.5281/Zenodo.1": "doi:10.5281/zenodo.1",
    "dark companion": None,
}


@pytest.mark.parametrize(("query", "key"), QUERIES.items())
def test_queries_are_read_as_the_search_page_does(query: str, key: str | None) -> None:
    assert obslib.query_identifier(query) == key


def test_words_are_those_of_the_search() -> None:
    assert obslib.STOP_WORDS == search.STOP_WORDS
    assert obslib.LETTERS == search.LETTERS
    for text in ["Erdős's problem #548", "𝔽_q-points of Ærø", "The C++ and ß", "GPT-5.5 via API"]:
        assert obslib.words(text) == search.words(text)


DECLARED = [
    ["Claude Opus 4.5"],
    ["Claude Code", "Claude"],
    ["GPT-5", "OpenAI"],
    ["an AI we do not know"],
    ["AI, not named"],
    ["Other AI"],
    ["Not stated"],
    ["Gemini 3 Pro", "DeepSeek-V3"],
    [],
]


@pytest.mark.parametrize("declared", DECLARED)
def test_declared_ai_is_read_as_the_pipeline_does(declared: list[str]) -> None:
    ours = obslib.Catalogue.load(REPOSITORY).classify(declared)
    theirs = ai_models.classify(ai_models.default(), declared)
    assert [(n["name"], n["company"], n["kind"]) for n in ours["names"]] == [
        (n.name, n.company, n.kind) for n in theirs.names
    ]
    assert ours["unknown"] == theirs.unknown


def test_the_last_full_day_leaves_out_disabled_sources(cache: Path) -> None:
    runs = obslib.load_runs(cache)
    assert runs["openaimath"] == utc(3)  # disabled, and read earlier than the others
    end = obslib.last_full_day(runs, obslib.enabled_sources(cache))
    enabled = [run for key, run in store.load_runs(cache / "data").items() if key != "openaimath"]
    assert end == build.last_full_day(enabled) == date(2026, 1, 5)


def test_totals_are_counted_as_the_pages_do(cache: Path, manifest: dict[str, Any]) -> None:
    end = date(2026, 1, 5)
    days = [end - timedelta(days=n) for n in range(6, -1, -1)]
    for source in ("skydex", "lefttosolve", "aixiv"):
        records = obslib.load_state(cache, source, manifest).values()
        ours = [sum(obslib.counts_on(r, day) for r in records) for day in days]
        assert ours == build.daily_totals(store.load_state(cache / "data", source).values(), days)


def test_excluded_records_are_those_of_the_store(cache: Path) -> None:
    assert obslib.excluded(cache) == store.excluded(cache / "data")
