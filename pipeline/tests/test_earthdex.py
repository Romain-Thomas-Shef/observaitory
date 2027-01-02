"""Tests against real Earthdex files; see fixtures/earthdex/README.md."""

import json
import subprocess
from datetime import UTC, date, datetime
from pathlib import Path
from urllib.parse import unquote

import httpx
import pytest

from pipeline.config import load_sources
from pipeline.crossmatch import keys
from pipeline.github import Repository
from pipeline.github import added_by as read_added
from pipeline.records import Record
from pipeline.sources import earthdex
from pipeline.sources.base import Listing

FIXTURES = Path(__file__).parent / "fixtures" / "earthdex"
NOW = datetime(2027, 1, 2, 4, tzinfo=UTC)
SOURCE = load_sources()["earthdex"]
LANDSLIDES = "helene-ashe-county-landslides-2024"
WITHHELD = "forest-ring-bank-2026"
METHANE = "emit-methane-ghgrp-crossmatch-2026"
WHALE = "52-hz-cetacean-call-001"
KILAUEA = "kilauea-ep59-multimodality-2026"
FOLLOW_UP = f"{KILAUEA}/continuous-2026-false-alarms"


class FakeGitHub:
    """Answers from the saved files."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch, fixtures: Path = FIXTURES) -> None:
        self.trees = {
            "findings": json.loads((fixtures / "findings.json").read_text()),
            "findings/followups": json.loads((fixtures / "followups.json").read_text()),
        }
        root = fixtures / "files"
        self.texts = {p.relative_to(root).as_posix(): p.read_text() for p in root.rglob("*.md")}
        self.timestamps = json.loads((root / "findings/_timestamps.json").read_text())
        self.log = (fixtures / "added.log").read_text()
        self.client = httpx.Client(transport=httpx.MockTransport(self.answer))
        monkeypatch.setattr(Repository, "texts", lambda _, *patterns: self.texts)
        monkeypatch.setattr(Repository, "added_by", lambda _, folder: read_added(self.log))

    def answer(self, request: httpx.Request) -> httpx.Response:
        path = unquote(request.url.path)
        if request.url.host == "raw.githubusercontent.com":
            assert path.endswith("findings/_timestamps.json")
            return httpx.Response(200, json=self.timestamps)
        assert request.url.host == "api.github.com", "only GitHub is read, never the website"
        if path.endswith("/commits/HEAD"):
            return httpx.Response(200, json={"sha": "abc"})
        if path.endswith("/commits"):
            commit = {"committer": {"date": "2027-01-01T12:00:00Z"}}
            return httpx.Response(200, json=[{"sha": "abc", "commit": commit}])
        return httpx.Response(200, json=self.trees[path.partition("git/trees/abc:")[2]])

    def fetch(self, known: dict[str, str | None] | None = None) -> Listing:
        return earthdex.fetch(SOURCE, known or {}, self.client, NOW)


@pytest.fixture
def github(monkeypatch: pytest.MonkeyPatch) -> FakeGitHub:
    return FakeGitHub(monkeypatch)


def records(listing: Listing) -> dict[str, Record]:
    found = [r for raw in listing.changed for r in earthdex.to_records(SOURCE, raw)]
    return {r.source_id: r for r in found}


def test_lists_findings_and_follow_ups_and_no_other_file(github: FakeGitHub) -> None:
    listing = github.fetch()
    expected = {LANDSLIDES, WITHHELD, METHANE, WHALE, KILAUEA, FOLLOW_UP}
    assert set(listing.listed) == {f"earthdex:{i}" for i in expected}
    assert set(records(listing)) == expected
    assert listing.warnings == []


def test_a_finding_becomes_one_result(github: FakeGitHub) -> None:
    record = records(github.fetch())[LANDSLIDES]
    assert record.kind == "result"
    assert record.title == (
        "Two landslides from Hurricane Helene that public landslide maps do not show"
    )
    assert record.url == f"https://earthdex.org/{LANDSLIDES}"
    assert (record.field, record.subfield) == ("earth_science", "Geology")
    assert record.batch_size == 2
    assert record.published_at == datetime.fromisoformat(
        github.timestamps["findings"][LANDSLIDES]["at"]
    )


def test_a_follow_up_is_linked_to_its_finding(github: FakeGitHub) -> None:
    record = records(github.fetch())[FOLLOW_UP]
    assert (record.kind, record.parent_id) == ("follow_up", f"earthdex:{KILAUEA}")
    assert record.url.endswith(f"/{KILAUEA}#followup-continuous-2026-false-alarms")
    assert (record.field, record.subfield) == ("earth_science", None)


def test_topics_give_the_area_and_the_field(github: FakeGitHub) -> None:
    found = records(github.fetch())
    assert (found[WHALE].field, found[WHALE].subfield) == ("biology", "Biology")
    assert (found[WITHHELD].field, found[WITHHELD].subfield) == ("archaeology", "Archaeology")
    assert (found[METHANE].field, found[METHANE].subfield) == ("earth_science", "Environment")


def test_an_unknown_topic_is_reported_and_gives_no_area(github: FakeGitHub) -> None:
    path = f"findings/{LANDSLIDES}.md"
    github.texts[path] = github.texts[path].replace("topic: geology", "topic: oceans")
    listing = github.fetch()
    assert any("unknown topic 'oceans'" in w for w in listing.warnings)
    assert records(listing)[LANDSLIDES].subfield is None


def test_no_place_is_stored(github: FakeGitHub) -> None:
    for record in records(github.fetch()).values():
        assert record.position is None
        assert record.objects == []
        assert "36.54112" not in repr(record)


def test_identifiers_are_kept_only_when_the_place_is_public(github: FakeGitHub) -> None:
    path = f"findings/{WITHHELD}.md"
    github.texts[path] = github.texts[path].replace("identifiers: []", "identifiers: [A scene]")
    found = records(github.fetch())
    assert found[WITHHELD].identifiers == []
    assert "US EPA GHGRP (2010-2023)" in found[METHANE].identifiers


def test_a_doi_names_the_data_used_and_matches_nothing(github: FakeGitHub) -> None:
    record = records(github.fetch())[METHANE]
    assert any(i.startswith("DOI:") for i in record.identifiers)
    assert keys(record) == {("work", f"earthdex:{METHANE}")}


def test_declared_ai_comes_from_credits_and_commits(github: FakeGitHub) -> None:
    found = records(github.fetch())
    assert "Claude" in found[LANDSLIDES].ai_models
    assert any("Opus" in name for name in found[FOLLOW_UP].ai_models)
    assert not found[KILAUEA].ai_models


def test_submitters_are_counted_and_never_named(github: FakeGitHub) -> None:
    listing = github.fetch()
    assert listing.contributors == 5
    assert listing.contributor_history[date(2027, 1, 2)] == 5
    assert all("person-" not in repr(r) for r in records(listing).values())


def test_only_new_and_changed_files_are_returned(github: FakeGitHub) -> None:
    known = dict(github.fetch().listed)
    again = github.fetch(known)
    assert again.changed == [] and again.listed == known and again.contributor_history == {}
    known[f"earthdex:{WHALE}"] = "older"
    assert [raw.source_id for raw in github.fetch(known).changed] == [WHALE]


def test_a_finding_without_a_publication_time_waits(github: FakeGitHub) -> None:
    del github.timestamps["findings"][WHALE]
    listing = github.fetch()
    assert f"earthdex:{WHALE}" not in listing.listed
    assert any("no publication time yet" in w for w in listing.warnings)
    # Once stored, it stays as it was rather than counting as removed.
    assert github.fetch({f"earthdex:{WHALE}": "x"}).listed[f"earthdex:{WHALE}"] == "x"


def test_a_withdrawn_finding_is_recorded_as_such(github: FakeGitHub) -> None:
    path = f"findings/{LANDSLIDES}.md"
    github.texts[path] = github.texts[path].replace("status:", "withdrawn: true\nstatus:")
    record = records(github.fetch())[LANDSLIDES]
    assert record.status == "withdrawn"
    assert record.withdrawn_at == datetime(2027, 1, 1, 12, tzinfo=UTC)


def test_unreadable_commits_leave_the_credit_lines(
    github: FakeGitHub, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fail(_: Repository, folder: str) -> dict[str, str]:
        raise subprocess.CalledProcessError(128, "git")

    monkeypatch.setattr(Repository, "added_by", fail)
    listing = github.fetch()
    assert any("only credit lines name the AI" in w for w in listing.warnings)
    assert "Claude" in records(listing)[LANDSLIDES].ai_models
