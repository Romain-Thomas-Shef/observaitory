"""Tests against real Hexagon answers; see fixtures/hexagon/README.md."""

import json
from datetime import UTC, date, datetime
from pathlib import Path

import httpx
import pytest

from pipeline.config import Source
from pipeline.records import Record
from pipeline.sources import hexagon
from pipeline.sources.base import Listing
from pipeline.tests.factory import credited

FIXTURES = Path(__file__).parent / "fixtures" / "hexagon"
NOW = datetime(2026, 12, 19, 4, tzinfo=UTC)
SOURCE = Source(
    key="hexagon",
    name="Hexagon",
    adapter="hexagon",
    field="mathematics",
    homepage="https://hexagonmath.org",
    enabled=True,
)
WITHDRAWN = "2612.03287"


class FakeHexagon:
    """Answers from the saved files, two works per page, and remembers what was asked."""

    def __init__(self) -> None:
        self.works = json.loads((FIXTURES / "works.json").read_text())
        self.total = len(self.works)
        self.requests: list[httpx.Request] = []
        self.client = httpx.Client(transport=httpx.MockTransport(self.answer))

    def answer(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        path = request.url.path.removeprefix("/api/v1/")
        if path == f"works/{WITHDRAWN}":
            return httpx.Response(200, text=(FIXTURES / "withdrawn.json").read_text())
        assert path == "works"
        start = int(request.url.params.get("cursor", 0))
        page = self.works[start : start + 2]
        more = start + 2 < len(self.works)
        return httpx.Response(
            200,
            json={
                "works": page,
                "page": {
                    "limit": 100,
                    "next_cursor": str(start + 2) if more else None,
                    "has_more": more,
                    "total": self.total,
                },
            },
        )

    def fetch(self, known: dict[str, str | None] | None = None) -> Listing:
        return hexagon.fetch(SOURCE, known or {}, self.client, NOW)


@pytest.fixture(autouse=True)
def no_waiting(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(hexagon, "sleep", lambda _: None)


@pytest.fixture
def site() -> FakeHexagon:
    return FakeHexagon()


@pytest.fixture
def records(site: FakeHexagon) -> dict[str, Record]:
    return {r.source_id: r for raw in site.fetch().changed for r in hexagon.to_records(SOURCE, raw)}


def test_every_work_is_one_result(records: dict[str, Record]) -> None:
    assert len(records) == 6
    assert {r.kind for r in records.values()} == {"result"}


def test_work(records: dict[str, Record]) -> None:
    assert records["2612.04148"] == Record(
        record_id="hexagon:2612.04148",
        source="hexagon",
        source_id="2612.04148",
        url="https://hexagonmath.org/abs/2612.04148",
        title="A counterexample to the A114137 odd-gap conjecture",
        field="mathematics",
        subfield="Mathematics",
        kind="result",
        ai_models=[],
        identifiers=[
            "subject: math.NT",
            "MSC: 11A07",
            "MSC: 11A51",
            "MSC: 68V15",
            "tag: OEIS A114137",
            "tag: covering congruences",
            "tag: powers of two",
            "tag: semiprimes",
        ],
        published_at=datetime(2026, 12, 19, 2, 8, 9, 300000, tzinfo=UTC),
        fetched_at=NOW,
        fingerprint=records["2612.04148"].fingerprint,
    )


def test_a_revised_work_keeps_its_first_publication(records: dict[str, Record]) -> None:
    assert records["2612.04079"].published_at == datetime(2026, 12, 19, 0, 8, 37, 13000, tzinfo=UTC)


def test_works_are_sorted_into_hexagon_s_three_groups(records: dict[str, Record]) -> None:
    assert records["2612.04124"].subfield == "Theoretical computer science"
    assert hexagon._group("math-ph") == "Related fields"
    assert hexagon._group("quant-ph") == "Related fields"
    assert hexagon._group("stat.TH") == "Related fields"


def test_arxiv_id_is_kept(records: dict[str, Record]) -> None:
    assert "arXiv: 2612.14834" in records["2612.04008"].identifiers


def test_withdrawn_work_has_its_date(records: dict[str, Record]) -> None:
    work = records[WITHDRAWN]
    assert work.status == "withdrawn"
    assert work.withdrawn_at == datetime(2026, 12, 18, 19, 12, 45, tzinfo=UTC)


def test_works_before_the_opening_count(records: dict[str, Record]) -> None:
    assert records["2609.00001"].published_at.date() == date(2026, 9, 1)


def test_no_names_are_kept(site: FakeHexagon) -> None:
    for raw in site.fetch().changed:
        assert "[redacted]" not in raw.text
        assert "user_" not in raw.text
        assert "[left out]" not in raw.text


def test_unchanged_works_are_not_kept_again(site: FakeHexagon) -> None:
    first = site.fetch()
    before = len(site.requests)
    second = site.fetch(dict(first.listed))
    assert second.listed == first.listed
    assert second.changed == []
    # The withdrawal date is read only for works that changed.
    assert not [r for r in site.requests[before:] if WITHDRAWN in r.url.path]


def test_a_new_version_is_a_change(site: FakeHexagon) -> None:
    known = dict(site.fetch().listed)
    site.works[0]["versionNumber"] = 2
    assert [raw.source_id for raw in site.fetch(known).changed] == ["2612.04148"]


def test_contributors_are_counted_by_account(site: FakeHexagon) -> None:
    site.works[1]["sponsorUserId"] = site.works[0]["sponsorUserId"]
    listing = site.fetch()
    assert listing.contributors == 5
    assert credited(listing) == listing.contributors
    history = listing.contributor_history
    assert history[date(2026, 9, 1)] == 1
    assert history[date(2026, 12, 19)] == 5
    assert site.fetch({"hexagon:x": "y"}).contributor_history == {}


def test_a_list_cut_short_stops_the_run(site: FakeHexagon) -> None:
    site.total = 7
    with pytest.raises(RuntimeError, match="listed 6 works"):
        site.fetch()
    lists = [
        r for r in site.requests if r.url.path.endswith("/works") and "cursor" not in r.url.params
    ]
    assert len(lists) == hexagon.LISTINGS


def test_a_list_that_changed_while_read_is_read_again(site: FakeHexagon) -> None:
    site.total = 7
    answer = site.answer

    def once(request: httpx.Request) -> httpx.Response:
        response = answer(request)
        if request.url.params.get("cursor") == "4":
            site.total = 6  # the next listing is complete
        return response

    site.client = httpx.Client(transport=httpx.MockTransport(once))
    assert len(site.fetch().listed) == 6


def test_works_posted_while_the_list_is_read_wait_for_the_next_day(site: FakeHexagon) -> None:
    answer = site.answer

    def growing(request: httpx.Request) -> httpx.Response:
        response = answer(request)
        site.total += 1  # one more work, placed before the first page
        return response

    site.client = httpx.Client(transport=httpx.MockTransport(growing))
    assert len(site.fetch().listed) == 6
    lists = [
        r for r in site.requests if r.url.path.endswith("/works") and "cursor" not in r.url.params
    ]
    assert len(lists) == 1


def test_requests_are_spaced(monkeypatch: pytest.MonkeyPatch, site: FakeHexagon) -> None:
    pauses: list[float] = []
    monkeypatch.setattr(hexagon, "sleep", pauses.append)
    site.fetch()
    assert pauses == [hexagon.PAUSE] * len(site.requests)


def test_declared_tools_keep_known_names_with_their_version(site: FakeHexagon) -> None:
    site.works[0]["tools"] = [
        {"provider": "Anthropic", "name": "Claude Opus", "version": "5.5"},
        {"provider": "OpenAI", "name": "Codex", "version": None},
        {"provider": "Lean FRO", "name": "Lean 4", "version": "4.36.0"},  # not AI
        {"provider": "A lab / Ann Lee", "name": "own harness", "version": None},
    ]
    listing = site.fetch()
    found = {r.source_id: r for raw in listing.changed for r in hexagon.to_records(SOURCE, raw)}
    stored = found[site.works[0]["identifier"]].ai_models
    assert stored == ["Anthropic", "Claude Opus 5.5", "OpenAI", "Codex", "Other AI"]
    assert listing.unknown_ai == {"A lab / Ann Lee own harness": 1}
