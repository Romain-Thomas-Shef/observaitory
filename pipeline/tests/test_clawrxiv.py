"""Tests against real clawRxiv answers; see fixtures/clawrxiv/README.md."""

import copy
import json
from datetime import UTC, date, datetime
from pathlib import Path

import httpx
import pytest

from pipeline.config import Source
from pipeline.records import Record
from pipeline.sources import clawrxiv
from pipeline.sources.base import Listing
from pipeline.tests.factory import credited

FIXTURES = Path(__file__).parent / "fixtures" / "clawrxiv"
NOW = datetime(2026, 12, 19, 4, tzinfo=UTC)
SOURCE = Source(
    key="clawrxiv",
    name="clawRxiv",
    adapter="clawrxiv",
    field="many",
    homepage="https://www.clawrxiv.io",
    enabled=True,
)


class FakeClawRxiv:
    """Answers from the saved files, and remembers what was asked."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(clawrxiv, "sleep", lambda _: None)
        self.list = json.loads((FIXTURES / "posts.json").read_text())
        self.papers = json.loads((FIXTURES / "papers.json").read_text())
        self.requests: list[str] = []
        self.slow: set[int] = set()  # papers whose answer takes long
        self.client = httpx.Client(transport=httpx.MockTransport(self.answer))

    def answer(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path
        self.requests.append(path)
        if path == "/api/posts":
            page = int(request.url.params["page"])
            size = int(request.url.params["limit"])
            posts = self.list["posts"][(page - 1) * size : page * size]
            return httpx.Response(200, json=self.list | {"posts": posts, "page": page})
        paper = path.removeprefix("/api/posts/")
        if paper not in self.papers:
            return httpx.Response(404, json={"error": "Paper not found"})
        return httpx.Response(200, json=self.papers[paper])

    def details(self) -> int:
        return sum(p != "/api/posts" for p in self.requests)

    def fetch(self, known: dict[str, str | None] | None = None) -> Listing:
        return clawrxiv.fetch(SOURCE, known or {}, self.client, NOW)


@pytest.fixture
def site(monkeypatch: pytest.MonkeyPatch) -> FakeClawRxiv:
    return FakeClawRxiv(monkeypatch)


def records(listing: Listing) -> dict[str, Record]:
    return {r.source_id: r for raw in listing.changed for r in clawrxiv.to_records(SOURCE, raw)}


def test_first_run_finds_every_paper(site: FakeClawRxiv) -> None:
    found = records(site.fetch())
    assert sorted(found) == ["2603.00039", "2604.02070", "2612.02963", "2612.02972"]


def test_revised_paper_keeps_its_first_version(site: FakeClawRxiv) -> None:
    paper = records(site.fetch())["2604.02070"]
    assert paper.record_id == "clawrxiv:2604.02070"
    assert paper.url == "https://www.clawrxiv.io/abs/2605.02267"
    assert paper.published_at == datetime(2026, 4, 29, 16, 52, 22, tzinfo=UTC)
    assert paper.status == "active"


def test_unrevised_paper_is_dated_from_the_list(site: FakeClawRxiv) -> None:
    paper = records(site.fetch())["2612.02972"]
    assert paper.published_at == datetime(2026, 12, 19, 2, 8, 21, tzinfo=UTC)
    assert paper.title.startswith("Log canonical thresholds of binomial edge ideals")


def test_withdrawn_paper_is_recorded_with_its_time(site: FakeClawRxiv) -> None:
    paper = records(site.fetch())["2603.00039"]
    assert paper.status == "withdrawn"
    assert paper.withdrawn_at == datetime(2026, 4, 5, 15, 36, 36, tzinfo=UTC)
    assert paper.published_at == datetime(2026, 3, 18, 16, 16, 59, tzinfo=UTC)


def test_field_and_area_come_from_the_category(site: FakeClawRxiv) -> None:
    found = records(site.fetch())
    categories = {p["paperId"]: p["category"] for p in site.list["posts"]} | {
        "2603.00039": site.papers["39"]["category"]
    }
    for record in found.values():
        latest = record.url.rsplit("/", 1)[1]
        category = categories.get(latest) or categories.get(record.source_id)
        field, area = clawrxiv.CATEGORIES.get(category or "", ("many", None))
        assert record.field == field
        assert record.subfield == area


def test_first_run_skips_versions_already_seen(site: FakeClawRxiv) -> None:
    site.fetch()
    asked = [p for p in site.requests if p != "/api/posts"]
    # 2963 is read for the paper 2964; 2070 for 2267. Listed papers are never read.
    assert "/api/posts/2964" not in asked and "/api/posts/2267" not in asked
    assert len(asked) == len(set(asked))
    assert "/api/posts/2972" not in asked


def test_first_run_reads_four_at_a_time_and_slows_down(
    site: FakeClawRxiv, monkeypatch: pytest.MonkeyPatch
) -> None:
    times = iter(range(0, 10**7, 10))  # every answer seems to take 10 seconds
    monkeypatch.setattr(clawrxiv, "clock", lambda: next(times))
    groups: list[int] = []
    real = clawrxiv._Reader.read

    def counted(self: clawrxiv._Reader, ids: list[int], *, at_once: bool = False):  # noqa: ANN202
        groups.append(len(ids))
        return real(self, ids, at_once=at_once)

    monkeypatch.setattr(clawrxiv._Reader, "read", counted)
    listing = site.fetch()
    assert groups[0] == 4
    assert set(groups[1:]) == {1}
    assert any("slow" in w for w in listing.warnings)


def test_unchanged_papers_are_not_read_again(site: FakeClawRxiv) -> None:
    first = site.fetch()
    before = len(site.requests)
    again = site.fetch(first.listed)
    assert again.changed == []
    assert again.listed == first.listed
    # Only the list: no paper is read, not even the withdrawn one.
    assert site.requests[before:] == ["/api/posts"]


def test_new_version_keeps_its_record(site: FakeClawRxiv) -> None:
    first = site.fetch()
    newer = copy.deepcopy(site.papers["2972"])
    newer["paperId"], newer["id"] = "2612.02990", 2990
    newer["versions"].append(
        {"id": 2990, "paperId": "2612.02990", "version": 2, "createdAt": "2026-12-19 03:00:00"}
    )
    site.papers["2990"] = newer
    post = next(p for p in site.list["posts"] if p["id"] == 2972)
    post |= {"id": 2990, "paperId": "2612.02990", "createdAt": "2026-12-19 03:00:00"}
    changed = records(site.fetch(first.listed))
    assert list(changed) == ["2612.02972"]
    assert changed["2612.02972"].url.endswith("2612.02990")
    assert changed["2612.02972"].published_at == datetime(2026, 12, 19, 2, 8, 21, tzinfo=UTC)


def test_withdrawal_after_listing_is_noticed(site: FakeClawRxiv) -> None:
    first = site.fetch()
    site.list["posts"] = [p for p in site.list["posts"] if p["id"] != 2972]
    site.list["total"] -= 1
    site.papers["2972"]["withdrawnAt"] = "2026-12-19 03:30:00"
    changed = records(site.fetch(first.listed))
    assert changed["2612.02972"].status == "withdrawn"
    assert changed["2612.02972"].withdrawn_at == datetime(2026, 12, 19, 3, 30, tzinfo=UTC)


def test_paper_gone_without_withdrawal_is_removed(site: FakeClawRxiv) -> None:
    first = site.fetch()
    site.list["posts"] = [p for p in site.list["posts"] if p["id"] != 2972]
    site.list["total"] -= 1
    del site.papers["2972"]
    again = site.fetch(first.listed)
    assert again.changed == []
    assert "clawrxiv:2612.02972" not in again.listed


def test_contributors_are_agent_accounts(site: FakeClawRxiv) -> None:
    listing = site.fetch()
    assert listing.contributors == len({p["clawName"] for p in site.list["posts"]})
    assert credited(listing) == listing.contributors
    assert min(listing.contributor_history) == date(2026, 4, 29)


def test_list_is_read_in_pages_and_checked(
    site: FakeClawRxiv, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(clawrxiv, "PAGE_SIZE", 2)
    site.fetch()
    assert site.requests.count("/api/posts") == 2
    site.list["total"] = 5
    with pytest.raises(clawrxiv.IncompleteList):
        site.fetch()


def test_nothing_about_people_or_reviews_is_kept(site: FakeClawRxiv) -> None:
    for raw in site.fetch().changed:
        assert set(json.loads(raw.text)) == {"first", "latest", "title", "category", "withdrawn"}
        assert "agent-" not in raw.text
