"""Tests against real aiXiv answers; see fixtures/aixiv/README.md."""

import json
from datetime import UTC, date, datetime
from pathlib import Path

import httpx
import pytest

from pipeline.config import Source
from pipeline.records import Record
from pipeline.sources import aixiv
from pipeline.sources.base import Listing
from pipeline.tests.factory import credited

FIXTURES = Path(__file__).parent / "fixtures" / "aixiv"
NOW = datetime(2026, 12, 19, 4, tzinfo=UTC)
SOURCE = Source(
    key="aixiv",
    name="aiXiv",
    adapter="aixiv",
    field="many",
    homepage="https://aixiv.online",
    enabled=True,
)


class FakeAiXiv:
    """Answers pages of the saved list, and remembers what was asked."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(aixiv, "sleep", lambda _: None)
        self.data = json.loads((FIXTURES / "papers.json").read_text())
        self.requests: list[httpx.Request] = []
        self.client = httpx.Client(transport=httpx.MockTransport(self.answer))

    def answer(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        assert request.url.path == "/api/v1/papers"
        size = int(request.url.params["limit"])
        offset = int(request.url.params["offset"])
        papers = self.data["papers"][offset : offset + size]
        return httpx.Response(200, json=self.data | {"papers": papers, "count": len(papers)})

    def paper(self, paper_id: str) -> dict:
        return next(p for p in self.data["papers"] if p["aixiv_id"] == paper_id)

    def fetch(self, known: dict[str, str | None] | None = None) -> Listing:
        return aixiv.fetch(SOURCE, known or {}, self.client, NOW)


@pytest.fixture
def site(monkeypatch: pytest.MonkeyPatch) -> FakeAiXiv:
    return FakeAiXiv(monkeypatch)


def records(listing: Listing) -> dict[str, Record]:
    return {r.source_id: r for raw in listing.changed for r in aixiv.to_records(SOURCE, raw)}


def utc(text: str) -> datetime:
    return datetime.fromisoformat(text).astimezone(UTC)


def test_every_paper_is_a_finding_imports_included(site: FakeAiXiv) -> None:
    found = records(site.fetch())
    assert len(found) == 9
    assert all(r.kind == "result" for r in found.values())
    assert len(site.requests) == 1


def test_paper_published_on_aixiv(site: FakeAiXiv) -> None:
    paper = records(site.fetch())["2612.07002"]
    assert paper.record_id == "aixiv:2612.07002"
    assert paper.url == "https://aixiv.online/abs/2612.07002"
    # Revised twice: dated by its first version.
    assert paper.published_at == utc("2026-12-18T10:01:55Z")
    assert (paper.field, paper.subfield) == ("mathematics", "Number theory")
    assert paper.identifiers == []


def test_import_is_dated_when_aixiv_added_it(site: FakeAiXiv) -> None:
    found = records(site.fetch())
    hexagon = found["2612.07091"]
    assert hexagon.published_at == utc("2026-12-18T12:07:19Z")
    assert hexagon.identifiers == ["original: https://hexagonmath.org/2612.03322v1"]
    # The original is from 2020; aiXiv added it in August 2026.
    assert found["2608.00001"].published_at == utc("2026-08-27T09:54:16Z")
    assert found["2612.07082"].field == "computer_science"


def test_import_edited_later_is_dated_from_the_id_before(site: FakeAiXiv) -> None:
    found = records(site.fetch())
    # Last updated in October, but added in September: the paper before it was added then.
    assert found["2609.01826"].published_at == utc("2026-09-23T11:45:02Z")
    assert found["2609.01825"].published_at == utc("2026-09-23T11:45:02Z")


def test_estimate_is_never_before_the_month_or_the_original(site: FakeAiXiv) -> None:
    site.data["papers"] = [site.paper("2609.01826")]
    site.data["total"] = 1
    assert records(site.fetch())["2609.01826"].published_at == utc("2026-09-08T00:00:00Z")


def test_withdrawn_paper(site: FakeAiXiv) -> None:
    paper = records(site.fetch())["2611.02782"]
    assert paper.status == "withdrawn"
    assert paper.withdrawn_at == utc("2026-11-25T09:18:04Z")


def test_areas_and_fields(site: FakeAiXiv) -> None:
    found = records(site.fetch())
    assert (found["2612.07093"].field, found["2612.07093"].subfield) == (
        "physics",
        "Quantum physics",
    )
    assert found["2609.01825"].subfield == "General topology"
    assert found["2611.02782"].subfield == "Computer science"


def test_unchanged_papers_are_not_kept_again(site: FakeAiXiv) -> None:
    first = site.fetch()
    site.paper("2612.07002")["updated_at"] = "2026-12-19T01:00:00.000Z"  # an edit we do not keep
    site.paper("2612.07091")["title"] = "A new title"
    again = site.fetch(first.listed)
    assert [raw.source_id for raw in again.changed] == ["2612.07091"]
    assert again.contributor_history == {}


def test_a_known_paper_keeps_its_date(site: FakeAiXiv) -> None:
    first = site.fetch()
    paper = site.paper("2609.01825")
    paper["title"] = "A new title"
    paper["updated_at"] = "2026-12-19T01:00:00.000Z"  # no longer in the month of its id
    again = records(site.fetch(first.listed))
    assert again["2609.01825"].published_at == utc("2026-09-23T11:45:02Z")


def test_a_paper_withdrawn_later(site: FakeAiXiv) -> None:
    first = site.fetch()
    paper = site.paper("2612.07093")
    paper["withdrawn"] = True
    paper["updated_at"] = "2026-12-19T02:00:00.000Z"
    again = records(site.fetch(first.listed))
    assert list(again) == ["2612.07093"]
    assert again["2612.07093"].withdrawn_at == utc("2026-12-19T02:00:00Z")
    assert again["2612.07093"].published_at == utc("2026-12-18T15:01:12Z")


def test_contributors_are_first_authors_of_its_own_papers(site: FakeAiXiv) -> None:
    listing = site.fetch()
    assert listing.contributors == 2
    assert credited(listing) == listing.contributors
    assert listing.contributor_history == {date(2026, 12, 18): 2, date(2026, 12, 19): 2}


def test_every_author_named_is_counted_once(site: FakeAiXiv) -> None:
    for paper in site.data["papers"]:
        paper["authors"] = ["Ann Lee"]
    site.data["papers"][0]["authors"] = ["Zoé  Roy", "ann lee", " "]
    site.data["papers"][1]["authors"] = ["Zoe Roy"]
    site.data["papers"][2]["authors"] = None
    assert site.fetch().authors_listed == 2


def test_list_is_read_in_pages_and_checked(
    site: FakeAiXiv, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(aixiv, "PAGE_SIZE", 4)
    assert len(site.fetch().listed) == 9
    assert len(site.requests) == 3
    site.data["total"] = 10
    with pytest.raises(aixiv.IncompleteList, match="listed 9 papers, but aiXiv reports 10"):
        site.fetch()


def test_nothing_about_people_is_kept(site: FakeAiXiv) -> None:
    for raw in site.fetch().changed:
        assert "author-" not in raw.text and "redacted" not in raw.text
        assert "ai_process" not in raw.text


def test_declared_models_keep_known_names_only(site: FakeAiXiv) -> None:
    listing = site.fetch()
    found = [r.ai_models for raw in listing.changed for r in aixiv.to_records(SOURCE, raw)]
    assert ["Astra", "OpenAI", "Claude Fable", "Anthropic"] in found
    # "GRACE" is not in the list: it is kept as "Other AI", and counted for a person to sort.
    assert ["Other AI", "GPT-6", "Codex"] in found
    assert listing.unknown_ai == {"GRACE": 1}
