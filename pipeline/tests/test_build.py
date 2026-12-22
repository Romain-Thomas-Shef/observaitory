import json
from dataclasses import replace
from datetime import UTC, date, datetime
from pathlib import Path

from pipeline import ai_models
from pipeline.build import (
    across_sources,
    behind,
    build,
    contributors_on,
    daily_totals,
    declared_ai,
    overview,
    source_page,
    unique_new,
    unique_totals,
)
from pipeline.config import Source, load_sources
from pipeline.crossmatch import match
from pipeline.records import Record
from pipeline.search import build_search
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


def test_contributions_count_until_withdrawn_and_include_follow_ups() -> None:
    records = [
        record("a", published_at=utc(1)),
        record("b", published_at=utc(2), status="withdrawn", withdrawn_at=utc(4)),
        record("c", published_at=utc(3), kind="follow_up", parent_id="example:a"),
        record("d", published_at=utc(3), batch_size=400),
    ]
    days = [date(2026, 1, n) for n in range(1, 6)]
    # The follow-up c counts too (spec §5.1).
    assert daily_totals(records, days) == [1, 2, 4, 3, 3]
    # Starting later does not lose what came before.
    assert daily_totals(records, days[2:]) == [4, 3, 3]


def test_days_are_utc_days() -> None:
    late = datetime.fromisoformat("2026-01-01T20:00:00-05:00").astimezone(UTC)
    days = [date(2026, 1, 1), date(2026, 1, 2)]
    assert daily_totals([record("a", published_at=late)], days) == [0, 1]


def pages(root: Path, sources: dict[str, Source]) -> None:
    """Write the pages' files, as before a site build."""
    build_search(root, sources, root / "search", "local")


def test_overview_stops_at_the_last_full_day_of_every_source(tmp_path: Path) -> None:
    (tmp_path / "sources.yaml").write_text(SOURCES)
    sources = load_sources(tmp_path / "sources.yaml")
    write_snapshot(tmp_path, "example", [record("a"), record("b", published_at=utc(4))], utc(5))
    other = record("c", source="other", record_id="other:c", published_at=utc(2))
    write_snapshot(tmp_path, "other", [other], utc(4))
    save_run(tmp_path, "example", utc(5))
    save_run(tmp_path, "other", utc(4))
    pages(tmp_path, sources)
    data = json.loads((tmp_path / "pages/overview.json").read_text())
    assert data["data"] == "local"
    assert data["dates"] == ["2026-01-01", "2026-01-02", "2026-01-03"]
    assert data["behind"] == {"sources": ["Other"], "lastRead": "2026-01-04"}
    assert data["sources"] == [
        {"key": "example", "name": "Example", "field": "Astronomy", "cumulative": [1, 1, 1]},
        {"key": "other", "name": "Other", "field": "Mathematics", "cumulative": [0, 1, 1]},
    ]


def test_a_disabled_source_is_left_out(tmp_path: Path) -> None:
    (tmp_path / "sources.yaml").write_text(SOURCES)
    sources = load_sources(tmp_path / "sources.yaml")
    for key in ("example", "other"):
        write_snapshot(tmp_path, key, [record("a", source=key, record_id=f"{key}:a")], utc(5))
        save_run(tmp_path, key, utc(5))
    pages(tmp_path, sources)
    assert (tmp_path / "pages/sources/other.json").exists()
    disabled = SOURCES.rpartition("enabled: true")
    (tmp_path / "sources.yaml").write_text(disabled[0] + "enabled: false" + disabled[2])
    pages(tmp_path, load_sources(tmp_path / "sources.yaml"))
    data = json.loads((tmp_path / "pages/overview.json").read_text())
    assert [s["key"] for s in data["sources"]] == ["example"]
    assert not (tmp_path / "pages/sources/other.json").exists()
    assert any((tmp_path / "snapshots").rglob("other*.parquet"))


def test_nothing_is_built_before_a_full_day(tmp_path: Path) -> None:
    (tmp_path / "sources.yaml").write_text(SOURCES)
    sources = load_sources(tmp_path / "sources.yaml")
    pages(tmp_path, sources)
    write_snapshot(tmp_path, "example", [record("a", published_at=utc(5))], utc(5))
    save_run(tmp_path, "example", utc(5))
    pages(tmp_path, sources)
    assert not list((tmp_path / "pages").rglob("*.json"))


def test_build_writes_the_registry_and_no_page_data(tmp_path: Path) -> None:
    (tmp_path / "sources.yaml").write_text(SOURCES)
    sources = load_sources(tmp_path / "sources.yaml")
    build(tmp_path, sources)
    assert not (tmp_path / "registry").exists()
    for key in ("example", "other"):
        same = record(
            "a", source=key, record_id=f"{key}:a", field="mathematics", identifiers=["erdos: 1"]
        )
        write_snapshot(tmp_path, key, [same], utc(5))
        save_run(tmp_path, key, utc(5))
    build(tmp_path, sources)
    names = {p.name for p in tmp_path.rglob("*.*") if p.is_file()}
    assert {"entities.parquet", "proposals.parquet"} <= names
    assert "overview.json" not in names


def test_source_page(tmp_path: Path) -> None:
    (tmp_path / "sources.yaml").write_text(SOURCES)
    source = load_sources(tmp_path / "sources.yaml")["example"]
    records = [
        record("a", subfield="Stars"),
        record("b", subfield="Stars", published_at=utc(2)),
        record("gone", published_at=utc(2), status="withdrawn", withdrawn_at=utc(3)),
        record("c", kind="follow_up", parent_id="example:a", published_at=utc(2)),
        record("d", kind="follow_up", parent_id="example:a", published_at=utc(3)),
        record("today", published_at=utc(4)),
    ]
    counts = {date(2026, 1, 1): 2, date(2026, 1, 3): 5, date(2026, 1, 4): 9}
    page = source_page(source, records, counts, date(2026, 1, 3), utc(4))
    assert page is not None
    assert page["cumulative"] == [1, 4, 4]
    assert page["newResults"] == [1, 2, 0]
    assert page["newFollowUps"] == [0, 1, 1]
    assert page["withdrawn"] == 1
    assert page["followUps"] == 2
    assert [c["count"] for c in page["contributors"]] == [2, 5]
    # Follow-ups c and d follow up a, so they take its area.
    assert page["subfields"] == [{"name": "Stars", "count": 4}]
    # "today" has no category; "gone" was withdrawn, so it is not counted.
    assert page["withoutCategory"] == 0
    assert sorted((r["title"], r["followUps"]) for r in page["sample"]) == [("a", 2), ("b", 0)]


def test_contributors_on_takes_the_last_count_up_to_the_day() -> None:
    counts = {date(2026, 1, 1): 3, date(2026, 1, 3): 7}
    assert contributors_on(counts, date(2026, 1, 2)) == 3
    assert contributors_on(counts, date(2026, 1, 5)) == 7
    assert contributors_on(counts, date(2025, 12, 31)) is None


def test_the_sources_that_keep_the_last_day_back() -> None:
    assert behind({"a": utc(5), "b": utc(5, 23)}) == []
    assert behind({"a": utc(5), "b": utc(3), "c": utc(4), "d": utc(3, 1)}) == ["b", "d"]


def test_the_front_page_says_when_the_data_was_fetched(tmp_path: Path) -> None:
    (tmp_path / "sources.yaml").write_text(SOURCES)
    sources = load_sources(tmp_path / "sources.yaml")
    states = {"example": [record("a", published_at=utc(1))]}
    data = overview(sources, states, date(2026, 1, 3), fetched_at=utc(4))
    assert data is not None and data["fetchedAt"] == utc(4).isoformat()
    assert "fetchedAt" not in (overview(sources, states, date(2026, 1, 3)) or {})


def test_unique_counts_each_work_once_under_its_first_posting() -> None:
    def at(source: str, source_id: str, **changes: object) -> Record:
        return record(source_id, record_id=f"{source}:{source_id}", source=source, **changes)

    records = [
        at("hexagon", "2609.00001", published_at=utc(1)),
        # A copy of the Hexagon work, posted later: not new, and not counted again.
        at(
            "aixiv",
            "1",
            published_at=utc(3),
            identifiers=["original: https://hexagonmath.org/2609.00001"],
        ),
        # Same problem, different work: both count.
        at("lefttosolve", "p", title="A000001", published_at=utc(2)),
        at("aixiv", "2", title="On A000001", published_at=utc(3)),
        at("aixiv", "3", published_at=utc(3), kind="follow_up", parent_id="aixiv:2"),
        # Withdrawn: counted on the day it was published, out of the total once withdrawn.
        at("aixiv", "4", published_at=utc(2), status="withdrawn", withdrawn_at=utc(4)),
    ]
    days = [date(2026, 1, n) for n in range(1, 5)]
    entities = match(records)
    assert unique_totals(records, entities, days) == [1, 3, 5, 4]
    assert unique_new(records, entities, days) == [1, 2, 2, 0]


def test_across_sources_counts_copies_and_shared_problems() -> None:
    def at(source: str, source_id: str, **changes: object) -> Record:
        return record(
            source_id,
            record_id=f"{source}:{source_id}",
            source=source,
            source_id=source_id,
            **changes,
        )

    sources = load_sources(Path("sources.yaml"))
    entities = match(
        [
            at("hexagon", "2609.00001", published_at=utc(2)),
            at("aixiv", "1", identifiers=["original: https://hexagonmath.org/2609.00001"]),
            at("lefttosolve", "p", title="A000001", published_at=utc(1)),
            at("aixiv", "2", title="On A000001", published_at=utc(3)),
            at("palomar", "q", title="Erdős problem #5", published_at=utc(1)),
            at("aixiv", "3", title="Erdős Problem #5", published_at=utc(1, 6)),
        ]
    )
    assert across_sources("aixiv", sources, entities) == {
        "copies": [{"source": "Hexagon", "count": 1}],
        "sharedProblems": 2,
    }
    assert across_sources("hexagon", sources, entities)["copies"] == [
        {"source": "aiXiv", "count": 1}
    ]
    assert across_sources("skydex", sources, entities) == {
        "copies": [],
        "sharedProblems": 0,
    }


def test_declared_ai_counts_models_and_tools_per_contribution() -> None:
    catalogue = ai_models.load()
    records = [
        record("a", ai_models=["claude-opus-5-5", "claude-code"]),
        record("b", ai_models=["gpt-6.2-sol", "codex", "claude-opus-5-5"]),
        record("c", ai_models=["Other AI"]),
        record("d", ai_models=["AI, not named"]),
        record("e"),
        record("f", ai_models=["codex"]),
    ]
    found = declared_ai(records, catalogue)
    assert found == {
        "total": 6,
        "stated": 4,
        "models": [
            {"name": "Claude Opus 5.5", "company": "Anthropic", "count": 2},
            {"name": "GPT-6.2 Sol", "company": "OpenAI", "count": 1},
        ],
        "tools": [
            {"name": "Codex", "company": "OpenAI", "count": 2},
            {"name": "Claude Code", "company": "Anthropic", "count": 1},
        ],
        "other": 1,
        # d says AI was used without naming it; f names only a tool.
        "noModel": 2,
        # c names an AI we do not know, d an unnamed one: neither names a tool.
        "noTool": 2,
        # e mentions no AI.
        "noAi": 1,
    }
    assert declared_ai([record("e")], catalogue) is None


def test_own_and_imported_papers(tmp_path: Path) -> None:
    (tmp_path / "sources.yaml").write_text(SOURCES)
    source = load_sources(tmp_path / "sources.yaml")["example"]
    records = [
        record("a"),
        record("b", identifiers=["original: https://arxiv.org/abs/2611.11645"]),
        record("c", identifiers=["original: https://example.org/c"]),
        record("gone", status="withdrawn", withdrawn_at=utc(2)),
    ]
    end, authors = date(2026, 1, 3), {date(2026, 1, 2): 7, date(2026, 1, 4): 9}
    page = source_page(source, records, {}, end, utc(4), authors_listed=authors)
    assert page is not None and "imports" not in page
    source = replace(source, imports="https://example.org/about")
    page = source_page(source, records, {}, end, utc(4), authors_listed=authors)
    assert page is not None
    assert page["imports"] == {
        "own": 1,
        "imported": 2,
        "explained": "https://example.org/about",
        "authors": 7,
    }
    # Not counted yet: the page leaves the number out.
    page = source_page(source, records, {}, end, utc(4))
    assert page is not None and "authors" not in page["imports"]


def test_unique_totals_count_a_work_once_from_its_first_listing() -> None:
    def at(source: str, source_id: str, **changes: object) -> Record:
        return record(
            source_id,
            record_id=f"{source}:{source_id}",
            source=source,
            source_id=source_id,
            **changes,
        )

    records = [
        # One work on two sources: counts once, from the earlier listing.
        at("hexagon", "2609.00001", published_at=utc(3)),
        at(
            "aixiv",
            "1",
            published_at=utc(2),
            identifiers=["original: https://hexagonmath.org/2609.00001"],
        ),
        # Alone, withdrawn on day 4.
        at(
            "aixiv",
            "2",
            title="Other",
            published_at=utc(1),
            status="withdrawn",
            withdrawn_at=utc(4),
        ),
        # A copy withdrawn while the other listing stays: still counts.
        at(
            "hexagon",
            "2609.00002",
            title="Third",
            published_at=utc(2),
            status="withdrawn",
            withdrawn_at=utc(3),
        ),
        at(
            "aixiv",
            "3",
            title="Third copy",
            published_at=utc(3),
            identifiers=["original: https://hexagonmath.org/2609.00002"],
        ),
        # Not a contribution.
        at("aixiv", "4", title="Paper", kind="other"),
    ]
    entities = match(records)
    days = [date(2026, 1, d) for d in range(1, 6)]
    assert unique_totals(records, entities, days) == [1, 3, 3, 2, 2]
    # Only active listings are matched (§6.2), so the third work's copy is new again on day 3.
    assert unique_new(records, entities, days) == [1, 2, 1, 0, 0]
    # Without matching, each listing counts.
    assert unique_totals(records, [], days)[2] == 4
