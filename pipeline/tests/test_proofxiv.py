"""Tests against real ProofXiv answers; see fixtures/proofxiv/README.md."""

import json
from datetime import UTC, date, datetime
from pathlib import Path

import httpx
import pytest

from pipeline.config import Source
from pipeline.records import Record
from pipeline.sources import proofxiv
from pipeline.sources.base import Listing
from pipeline.tests.factory import credited

FIXTURES = Path(__file__).parent / "fixtures" / "proofxiv"
NOW = datetime(2026, 12, 19, 4, tzinfo=UTC)
SOURCE = Source(
    key="proofxiv",
    name="ProofXiv",
    adapter="proofxiv",
    field="mathematics",
    homepage="https://proofxiv.org",
    enabled=True,
)
NEWEST = "b003bef9-7d5a-46fb-ba5a-15ed6a5c77fe"
VERSIONS = "09c26151-e168-48b3-9d29-dde0165fe82e"
TWO_PROBLEMS = "1c3aeb91-2a22-46b8-8398-b9c3399b8d5e"


class FakeProofXiv:
    """Answers the saved list, details and problems, and remembers what was asked."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(proofxiv, "sleep", lambda _: None)
        self.papers = json.loads((FIXTURES / "papers.json").read_text())
        self.details = json.loads((FIXTURES / "details.json").read_text())
        self.problems = json.loads((FIXTURES / "problems.json").read_text())
        self.total: str | None = str(len(self.papers))
        self.requests: list[httpx.Request] = []
        self.client = httpx.Client(transport=httpx.MockTransport(self.answer))

    def answer(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        path = request.url.path.removeprefix("/api/v1/")
        if path == "papers":
            start = int(request.url.params["offset"])
            size = int(request.url.params["limit"])
            headers = {"X-Total-Count": self.total} if self.total else {}
            return httpx.Response(200, json=self.papers[start : start + size], headers=headers)
        kind, _, key = path.partition("/")
        found = (self.details if kind == "papers" else self.problems).get(key)
        return httpx.Response(200, json=found) if found else httpx.Response(404)

    def fetch(self, known: dict[str, str | None] | None = None) -> Listing:
        return proofxiv.fetch(SOURCE, known or {}, self.client, NOW)


@pytest.fixture
def site(monkeypatch: pytest.MonkeyPatch) -> FakeProofXiv:
    return FakeProofXiv(monkeypatch)


def records(listing: Listing) -> dict[str, Record]:
    return {r.source_id: r for raw in listing.changed for r in proofxiv.to_records(SOURCE, raw)}


def test_every_paper_is_one_result(site: FakeProofXiv) -> None:
    found = records(site.fetch())
    assert len(found) == 6
    assert all(r.kind == "result" and r.status == "active" for r in found.values())


def test_paper_record(site: FakeProofXiv) -> None:
    paper = records(site.fetch())[NEWEST]
    assert paper.record_id == f"proofxiv:{NEWEST}"
    assert paper.url == f"https://proofxiv.org/papers/{NEWEST}"
    assert paper.published_at == datetime(2026, 12, 15, 15, 53, 25, 270278, tzinfo=UTC)
    assert paper.field == "mathematics"
    assert paper.subfield == "Number theory"
    assert paper.identifiers == [
        "Erdős problem: 142",
        "ProofXiv problem: erdos-problem-142-erdos-142",
    ]


def test_versions_count_once_dated_by_the_first(site: FakeProofXiv) -> None:
    paper = records(site.fetch())[VERSIONS]
    assert paper.published_at == datetime(2026, 12, 12, 17, 20, 12, 216917, tzinfo=UTC)
    assert paper.subfield is None
    assert paper.identifiers == []


def test_category_is_the_domain_of_the_first_problem(site: FakeProofXiv) -> None:
    paper = records(site.fetch())[TWO_PROBLEMS]
    assert len(paper.identifiers) == 2
    assert paper.subfield == "Analysis"


def test_nothing_about_people_or_labels_is_kept(site: FakeProofXiv) -> None:
    listing = site.fetch()
    text = " ".join(raw.text for raw in listing.changed)
    for left_out in ("account-", "left out", "C1", "C2", "C3", "byline", "level", "labels"):
        assert left_out not in text


def test_submitters_are_counted_by_day(site: FakeProofXiv) -> None:
    listing = site.fetch()
    assert listing.contributors == 3
    assert credited(listing) == listing.contributors
    assert listing.contributor_history[date(2026, 11, 4)] == 1
    assert listing.contributor_history[date(2026, 12, 19)] == 3


def test_unchanged_papers_are_not_kept_again(site: FakeProofXiv) -> None:
    first = site.fetch()
    again = site.fetch(dict(first.listed))
    assert again.changed == []
    assert again.listed == first.listed
    assert again.contributor_history == {}


def test_a_retracted_or_hidden_paper_is_withdrawn(site: FakeProofXiv) -> None:
    first = site.fetch()
    site.papers[0]["level"] = "R"
    site.papers[1]["hidden"] = True
    again = records(site.fetch(dict(first.listed)))
    assert set(again) == {NEWEST, site.papers[1]["id"]}
    assert all(r.status == "withdrawn" and r.withdrawn_at == NOW for r in again.values())


@pytest.mark.parametrize("total", ["7", "5", None])
def test_a_list_that_does_not_match_the_total_fails(site: FakeProofXiv, total: str | None) -> None:
    site.total = total
    with pytest.raises(proofxiv.IncompleteList, match="listed 6 papers, but ProofXiv reports"):
        site.fetch()


def test_a_list_of_several_pages_is_read_whole(
    site: FakeProofXiv, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(proofxiv, "PAGE_SIZE", 3)
    assert len(site.fetch().listed) == 6


def test_requests_are_polite(site: FakeProofXiv) -> None:
    site.fetch()
    lists = [r for r in site.requests if r.url.path == "/api/v1/papers"]
    assert len(lists) == 1
    # Each problem is read once per run, even when several papers address it.
    problems = [r.url.path for r in site.requests if "/problems/" in r.url.path]
    assert len(problems) == len(set(problems))


def test_declared_ai_is_read_from_the_byline_only() -> None:
    byline = "Ann Lee (ORCID 0000-0000-0000-0000) with Gemini (Google DeepMind) — run by ann"
    assert proofxiv._declared_ai(byline) == ["Gemini", "Google DeepMind"]
    assert proofxiv._declared_ai("Claude Dupont — run by claude") == []
