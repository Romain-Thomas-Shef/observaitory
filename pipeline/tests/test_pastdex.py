"""Tests against real Pastdex files; see fixtures/pastdex/README.md. What it shares with Earthdex
is tested there."""

from datetime import UTC, date, datetime
from pathlib import Path

import pytest

from pipeline.config import load_sources
from pipeline.crossmatch import keys
from pipeline.records import Record
from pipeline.sources import pastdex
from pipeline.sources.base import Listing
from pipeline.tests.test_earthdex import FakeGitHub

NOW = datetime(2027, 1, 2, 4, tzinfo=UTC)
SOURCE = load_sources()["pastdex"]
VENUS = "antikythera-mechanism-venus-001"
NIGHTS = "arabian-nights-jullanar-001"
ECLIPSES = "goryeosa-solar-eclipses-001"
INSCRIPTIONS = "edh-list-concordance-audit-001"
MOON = "lunar-eclipses-1808-001"
FOLLOW_UP = f"{ECLIPSES}/g085-wonjong-year-eleven"


@pytest.fixture
def github(monkeypatch: pytest.MonkeyPatch) -> FakeGitHub:
    return FakeGitHub(monkeypatch, Path(__file__).parent / "fixtures" / "pastdex")


def fetch(github: FakeGitHub) -> Listing:
    return pastdex.fetch(SOURCE, {}, github.client, NOW)


def records(listing: Listing) -> dict[str, Record]:
    found = [r for raw in listing.changed for r in pastdex.to_records(SOURCE, raw)]
    return {r.source_id: r for r in found}


def test_findings_and_follow_ups_become_records(github: FakeGitHub) -> None:
    listing = fetch(github)
    found = records(listing)
    assert set(found) == {VENUS, NIGHTS, ECLIPSES, INSCRIPTIONS, MOON, FOLLOW_UP}
    assert listing.warnings == []  # every topic is known
    venus = found[VENUS]
    assert venus.title == (
        "The hole in a bronze spoke offers little help in choosing the gears for Venus"
    )
    assert venus.url == f"https://pastdex.org/{VENUS}"
    assert (venus.kind, venus.field, venus.subfield) == ("result", "history", "Craft")
    assert found[INSCRIPTIONS].batch_size == 28
    reply = found[FOLLOW_UP]
    assert (reply.kind, reply.parent_id) == ("follow_up", f"pastdex:{ECLIPSES}")
    assert reply.url == f"https://pastdex.org/{ECLIPSES}#followup-g085-wonjong-year-eleven"


def test_identifiers_are_kept_unless_the_place_is_withheld(github: FakeGitHub) -> None:
    path = f"findings/{VENUS}.md"
    assert records(fetch(github))[VENUS].identifiers
    github.texts[path] = github.texts[path].replace("location: none", "location: withheld")
    assert records(fetch(github))[VENUS].identifiers == []


def test_a_doi_names_the_material_used(github: FakeGitHub) -> None:
    for source_id, record in records(fetch(github)).items():
        assert {k for role, k in keys(record) if role == "work"} == {f"pastdex:{source_id}"}


def test_declared_ai(github: FakeGitHub) -> None:
    found = records(fetch(github))
    assert "Claude Opus 5.6" in found[VENUS].ai_models
    assert found[ECLIPSES].ai_models == ["Claude"]
    assert found[MOON].ai_models == ["AI, not named"]


def test_a_handle_from_another_site_is_not_a_submitter(github: FakeGitHub) -> None:
    listing = fetch(github)
    assert listing.contributors == 4
    assert listing.contributor_history[date(2027, 1, 2)] == 4
