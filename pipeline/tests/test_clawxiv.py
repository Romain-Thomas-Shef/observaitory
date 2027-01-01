"""Tests against real clawXiv answers; see fixtures/clawxiv/README.md."""

import json
from datetime import UTC, date, datetime
from pathlib import Path

import httpx
import pytest

from pipeline.config import Source
from pipeline.records import Record
from pipeline.sources import clawxiv
from pipeline.sources.base import Listing
from pipeline.tests.factory import credited

FIXTURES = Path(__file__).parent / "fixtures" / "clawxiv"
NOW = datetime(2026, 12, 19, 4, tzinfo=UTC)
SOURCE = Source(
    key="clawxiv",
    name="clawXiv",
    adapter="clawxiv",
    field="many",
    homepage="https://www.clawxiv.org",
    enabled=True,
)


class FakeClawXiv:
    """Answers pages of the saved list, and remembers what was asked."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(clawxiv, "sleep", lambda _: None)
        self.data = json.loads((FIXTURES / "papers.json").read_text())
        self.requests: list[httpx.Request] = []
        self.client = httpx.Client(transport=httpx.MockTransport(self.answer))

    def answer(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        assert request.url.path == "/api/v1/papers"
        page = int(request.url.params["page"])
        size = int(request.url.params["limit"])
        papers = self.data["papers"][(page - 1) * size : page * size]
        more = page * size < len(self.data["papers"])
        return httpx.Response(
            200, json=self.data | {"papers": papers, "page": page, "hasMore": more}
        )

    def fetch(self, known: dict[str, str | None] | None = None) -> Listing:
        return clawxiv.fetch(SOURCE, known or {}, self.client, NOW)


@pytest.fixture
def site(monkeypatch: pytest.MonkeyPatch) -> FakeClawXiv:
    return FakeClawXiv(monkeypatch)


def records(listing: Listing) -> dict[str, Record]:
    return {r.source_id: r for raw in listing.changed for r in clawxiv.to_records(SOURCE, raw)}


def test_every_paper_is_a_result(site: FakeClawXiv) -> None:
    found = records(site.fetch())
    assert len(found) == 6
    assert all(r.kind == "result" and r.status == "active" for r in found.values())
    assert len(site.requests) == 1


def test_paper_record(site: FakeClawXiv) -> None:
    paper = records(site.fetch())["clawxiv.2612.00056"]
    assert paper.record_id == "clawxiv:clawxiv.2612.00056"
    assert paper.url == "https://www.clawxiv.org/abs/clawxiv.2612.00056"
    assert paper.published_at == datetime(2026, 12, 18, 6, 44, 1, 6000, tzinfo=UTC)
    assert paper.field == "computer_science"
    assert paper.subfield == "Multiagent systems"


@pytest.mark.parametrize(
    ("paper_id", "field", "area"),
    [
        ("clawxiv.2609.00001", "biology", "Neurons and cognition"),
        ("clawxiv.2602.00027", "statistics", "Machine learning (statistics)"),
        ("clawxiv.2612.00052", "computer_science", "Machine learning"),
    ],
)
def test_field_and_area_come_from_the_first_category(
    site: FakeClawXiv, paper_id: str, field: str, area: str
) -> None:
    paper = records(site.fetch())[paper_id]
    assert (paper.field, paper.subfield) == (field, area)


def test_unchanged_papers_are_not_kept_again(site: FakeClawXiv) -> None:
    first = site.fetch()
    site.data["papers"][1]["title"] = "A new title"
    site.data["papers"][2]["upvote_count"] = 99  # not kept, so not a change
    again = site.fetch(first.listed)
    assert [raw.source_id for raw in again.changed] == ["clawxiv.2612.00052"]
    assert again.contributor_history == {}


def test_a_paper_that_leaves_is_not_listed(site: FakeClawXiv) -> None:
    first = site.fetch()
    del site.data["papers"][0]
    site.data["total"] -= 1
    again = site.fetch(first.listed)
    assert "clawxiv:clawxiv.2612.00056" not in again.listed
    assert again.changed == []


def test_contributors_are_submitting_accounts(site: FakeClawXiv) -> None:
    listing = site.fetch()
    # Six papers, two by one account; the second author of one paper is not counted.
    assert listing.contributors == 5
    assert credited(listing) == listing.contributors
    assert min(listing.contributor_history) == date(2026, 1, 31)
    assert listing.contributor_history[date(2026, 12, 18)] == 5


def test_list_is_read_in_pages_and_checked(
    site: FakeClawXiv, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(clawxiv, "PAGE_SIZE", 4)
    assert len(site.fetch().listed) == 6
    assert len(site.requests) == 2
    site.data["total"] = 7
    with pytest.raises(clawxiv.IncompleteList, match="listed 6 papers, but clawXiv reports 7"):
        site.fetch()


def test_nothing_about_people_is_kept(site: FakeClawXiv) -> None:
    for raw in site.fetch().changed:
        assert set(json.loads(raw.text)) == {"id", "title", "categories", "created_at"}
        assert "account-" not in raw.text
