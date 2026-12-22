"""Tests against real Askully pages; see fixtures/askully/README.md."""

from datetime import UTC, date, datetime
from pathlib import Path

import httpx
import pytest

from pipeline.config import Source
from pipeline.crossmatch import keys
from pipeline.records import Record
from pipeline.sources import askully
from pipeline.sources.base import Listing
from pipeline.tests.factory import credited

FIXTURES = Path(__file__).parent / "fixtures" / "askully"
NOW = datetime(2026, 12, 19, 4, tzinfo=UTC)
SOURCE = Source(
    key="askully",
    name="Askully",
    adapter="askully",
    field="many",
    homepage="https://askully.org",
    enabled=True,
)
PAGE_2 = f"{askully.LIST}?page=2"
OLDER = """<nav class="pagination" aria-label="Pages">
  <span>Page 1 of 2</span>
  <a href="?page=2">Older →</a>
</nav></main>"""


class FakeAskully:
    """Answers from the saved pages, and remembers what was asked."""

    def __init__(self) -> None:
        self.list = (FIXTURES / "list.html").read_text()
        self.page_2 = (FIXTURES / "list-page-2.html").read_text()
        self.requests: list[str] = []
        self.client = httpx.Client(transport=httpx.MockTransport(self.answer))

    def answer(self, request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        self.requests.append(url)
        if url == askully.LIST:
            return httpx.Response(200, text=self.list)
        if url == PAGE_2:
            return httpx.Response(200, text=self.page_2)
        name = url.removeprefix(askully.LIST).strip("/")
        return httpx.Response(200, text=(FIXTURES / "posts" / f"{name}.html").read_text())

    def split_list(self) -> None:
        """Split the list into two pages, as the site does past 20 posts."""
        self.list = self.list.replace("of 5 posts", "of 6 posts").replace("</main>", OLDER)

    def fetch(self, known: dict[str, str | None] | None = None) -> Listing:
        return askully.fetch(SOURCE, known or {}, self.client, NOW)


@pytest.fixture(autouse=True)
def no_pause(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(askully, "sleep", lambda seconds: None)


@pytest.fixture
def site() -> FakeAskully:
    return FakeAskully()


def records(listing: Listing) -> dict[str, Record]:
    return {r.source_id: r for raw in listing.changed for r in askully.to_records(SOURCE, raw)}


def test_every_post_is_one_result(site: FakeAskully) -> None:
    found = records(site.fetch())
    assert len(found) == 5
    assert all(r.kind == "result" for r in found.values())
    assert len(site.requests) == 6  # the list, and each post once


def test_post_record(site: FakeAskully) -> None:
    post = records(site.fetch())["ASK-2612.00020"]
    assert post.url == "https://askully.org/posts/ASK-2612.00020/"
    assert post.title.startswith('The "Little Sea Snake" - Is the giant')
    assert post.published_at == datetime(2026, 12, 17, tzinfo=UTC)
    assert post.field == "astronomy"
    assert post.subfield == "Solar and Stellar Astrophysics (astro-ph.SR)"


def test_fields_from_domains(site: FakeAskully) -> None:
    found = records(site.fetch())
    assert found["ASK-2612.00017"].field == "mathematics"
    assert found["ASK-2612.00004"].field == "biology"


def test_declared_ai(site: FakeAskully) -> None:
    found = records(site.fetch())
    assert found["ASK-2612.00017"].ai_models == ["Claude Opus 5.5"]
    assert set(found["ASK-2612.00014"].ai_models) >= {"Claude Code", "Codex"}


def test_links_to_tracked_sources_are_the_same_work(site: FakeAskully) -> None:
    found = records(site.fetch())
    assert ("work", "skydex:tyc-9155-1507-1") in keys(found["ASK-2612.00020"])
    assert ("work", "palomar:palomar-2026-12-08-000054") in keys(found["ASK-2612.00007"])
    assert ("work", "doi:10.5281/zenodo.25330514") in keys(found["ASK-2612.00017"])
    # An arXiv link there is an earlier preprint by the author, not this work.
    assert not any(k.startswith("arxiv:") for _, k in keys(found["ASK-2612.00014"]))
    # A personal site is not tracked.
    assert all("github.io" not in i for i in found["ASK-2612.00007"].identifiers)


def test_nothing_about_people_status_or_checks_is_kept(site: FakeAskully) -> None:
    for raw in site.fetch().changed:
        assert "Person" not in raw.text
        assert "Open" not in raw.text and "left out" not in raw.text


def test_submitters_are_counted_once(site: FakeAskully) -> None:
    listing = site.fetch()
    assert listing.contributors == 4
    assert credited(listing) == listing.contributors
    assert listing.contributor_history[date(2026, 12, 19)] == 4
    assert min(listing.contributor_history) == date(2026, 12, 10)


def test_only_new_posts_are_read(site: FakeAskully) -> None:
    first = site.fetch()
    site.requests.clear()
    again = site.fetch(dict(first.listed))
    assert again.changed == [] and site.requests == [askully.LIST]


def test_a_list_cut_short_is_refused(site: FakeAskully) -> None:
    site.list = site.list.replace("of 5 posts", "of 25 posts")
    with pytest.raises(askully.IncompleteList, match="listed 5 posts, but Askully reports 25"):
        site.fetch()
    assert site.requests == [askully.LIST] * askully.LISTINGS


def test_every_page_of_the_list_is_read(site: FakeAskully, monkeypatch: pytest.MonkeyPatch) -> None:
    pauses: list[float] = []
    monkeypatch.setattr(askully, "sleep", pauses.append)
    site.split_list()
    listing = site.fetch()
    assert site.requests[:2] == [askully.LIST, PAGE_2]
    assert len(listing.listed) == 6
    assert listing.contributors == 5
    assert records(listing)["ASK-2612.00001"].published_at == datetime(2026, 12, 8, tzinfo=UTC)
    assert pauses == [askully.PAUSE] * len(site.requests)


def test_a_repeated_post_is_refused(site: FakeAskully) -> None:
    site.split_list()
    site.page_2 = site.page_2.replace("ASK-2612.00001", "ASK-2612.00004")
    with pytest.raises(askully.IncompleteList):
        site.fetch()


def test_the_list_is_read_again_if_a_post_arrives_meanwhile(site: FakeAskully) -> None:
    site.split_list()
    settled = site.page_2
    site.page_2 = settled.replace("of 6 posts", "of 7 posts")

    def settle(request: httpx.Request) -> httpx.Response:
        response = site.answer(request)
        if str(request.url) == PAGE_2:
            site.page_2 = settled
        return response

    site.client = httpx.Client(transport=httpx.MockTransport(settle))
    assert len(site.fetch().listed) == 6
    assert site.requests[:4] == [askully.LIST, PAGE_2] * 2


def test_a_list_without_a_total_is_refused(site: FakeAskully) -> None:
    site.list = site.list.replace("Showing", "Here are")
    with pytest.raises(ValueError, match="no longer says how many"):
        site.fetch()
