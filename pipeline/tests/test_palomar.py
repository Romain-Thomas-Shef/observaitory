"""Tests against real Palomar answers; see fixtures/palomar/README.md."""

import json
import re
import threading
from datetime import UTC, date, datetime
from pathlib import Path

import httpx
import pytest

from pipeline import github
from pipeline.ai_models import NOT_NAMED, OTHER, Reader
from pipeline.config import Source
from pipeline.records import Record
from pipeline.sources import palomar
from pipeline.sources.base import Listing
from pipeline.tests.factory import credited

FIXTURES = Path(__file__).parent / "fixtures" / "palomar"
NOW = datetime(2026, 12, 19, 4, tzinfo=UTC)
SOURCE = Source(
    key="palomar",
    name="Palomar",
    adapter="palomar",
    field="mathematics",
    homepage="https://palomar-registry.org",
    enabled=True,
)
SHORTENED = "PALOMAR-2026-11-27-000016"
FIRST = "PALOMAR-2026-12-18-000181"
# In the form of real files, which are not copied here as they name people.
DECLARED = """
project: {name: Example, authors: [{name: "[redacted]"}]}
automation:
  methods:
    - method: agent
      models: [Claude Opus 5.5, GPT-6]
      framework: Claude Code
      tool_setup: "[redacted] directed the work."
  notes: Reviewed by [redacted].
"""


class FakePalomar:
    """Answers from the saved files, two entries per page, and remembers what was asked."""

    def __init__(self) -> None:
        self.entries = json.loads((FIXTURES / "results.json").read_text())
        self.total = len(self.entries)
        self.conflicts = 0  # how many listings to answer with 409
        self.requests: list[httpx.Request] = []
        self.file: str | None = DECLARED  # what every project has
        self.copy: str | None = None  # what Palomar's copies have
        self.records_fail = self.github_fails = False
        self.unreadable: set[str] = set()  # repositories GitHub cannot read this time
        self.asked_files: list[tuple[str, str]] = []
        self.client = httpx.Client(transport=httpx.MockTransport(self.answer))

    def answer(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        path = request.url.path
        if str(request.url) == github.GRAPHQL:
            return self.answer_github(request)
        if path.startswith("/entries/"):
            if self.records_fail:
                return httpx.Response(404)
            record = json.loads((FIXTURES / "abbreviated-entry.json").read_text())
            place = {"formalization_metadata_path": "lean/formalization.yaml"}
            return httpx.Response(200, json=record | {"formalization": place})
        assert path == "/api/v1/results"
        start = int(request.url.params.get("cursor", 0))
        if start and self.conflicts:
            self.conflicts -= 1
            return httpx.Response(409, json={"message": "the registry changed"})
        more = start + 2 < len(self.entries)
        return httpx.Response(
            200,
            json={
                "entries": self.entries[start : start + 2],
                "totals": {"results": self.total, "projects": self.total},
                "next": str(start + 2) if more else None,
                "previous": None,
            },
        )

    def answer_github(self, request: httpx.Request) -> httpx.Response:
        assert request.headers["Authorization"] == "Bearer test-token"
        if self.github_fails:
            return httpx.Response(401)
        data: dict[str, object] = {}
        errors = []
        asked = r'(p\d+): repository\(owner: "(.+?)", name: "(.+?)"\) { object\(expression: "(.+?)"'
        for key, owner, name, file in re.findall(asked, json.loads(request.content)["query"]):
            self.asked_files.append((f"{owner}/{name}", file))
            text = self.copy if owner == "PalomarArchive" else self.file
            data[key] = {"object": {"text": text} if text is not None else None}
            if f"{owner}/{name}" in self.unreadable:
                data[key] = None
                errors.append({"path": [key], "type": "SERVICE_UNAVAILABLE"})
        return httpx.Response(200, json={"data": data, "errors": errors})

    def fetch(self, known: dict[str, str | None] | None = None) -> Listing:
        return palomar.fetch(SOURCE, known or {}, self.client, NOW)


@pytest.fixture(autouse=True)
def no_waiting(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(palomar, "sleep", lambda _: None)
    monkeypatch.setattr("pipeline.http.time.sleep", lambda _: None)


@pytest.fixture
def site(monkeypatch: pytest.MonkeyPatch) -> FakePalomar:
    monkeypatch.setenv("GITHUB_TOKEN", "test-token")
    return FakePalomar()


@pytest.fixture
def records(site: FakePalomar) -> dict[str, Record]:
    return {r.source_id: r for raw in site.fetch().changed for r in palomar.to_records(SOURCE, raw)}


def test_every_entry_is_one_result(records: dict[str, Record]) -> None:
    assert len(records) == 5
    assert {r.kind for r in records.values()} == {"result"}


def test_entry(records: dict[str, Record]) -> None:
    entry = records["PALOMAR-2026-12-18-000181"]
    assert entry == Record(
        record_id="palomar:PALOMAR-2026-12-18-000181",
        source="palomar",
        source_id="PALOMAR-2026-12-18-000181",
        url="https://palomar-registry.org/entry?id=PALOMAR-2026-12-18-000181",
        title=entry.title,
        field="mathematics",
        subfield="Computer science",
        kind="result",
        identifiers=entry.identifiers,
        ai_models=["Claude Opus 5.5", "GPT-6", "Claude Code"],
        published_at=datetime(2026, 12, 18, tzinfo=UTC),
        fetched_at=NOW,
        fingerprint=entry.fingerprint,
    )
    assert entry.identifiers[0] == "arXiv class: cs.IT"
    assert entry.title and "[redacted]" not in entry.title


def test_areas_are_groups_of_the_first_arxiv_class(records: dict[str, Record]) -> None:
    assert records["PALOMAR-2026-12-18-000137"].subfield == "Quantum physics"
    assert records["PALOMAR-2026-12-11-000012"].subfield == "Mathematics"
    assert palomar._group(["astro-ph.EP"]) == "Other"
    assert palomar._group([]) is None


def test_a_revised_entry_keeps_its_first_registration(records: dict[str, Record]) -> None:
    first = records["PALOMAR-2026-08-08-000001"]
    assert first.published_at == datetime(2026, 8, 8, tzinfo=UTC)


def test_a_shortened_title_is_read_whole(site: FakePalomar) -> None:
    full = json.loads((FIXTURES / "abbreviated-entry.json").read_text())["title"]
    shortened = next(e for e in site.entries if e["id"] == SHORTENED)
    shortened["title"] = full[:20] + "…"
    records = {raw.source_id: raw for raw in site.fetch().changed}
    assert json.loads(records[SHORTENED].text)["title"] == full
    # The whole title does not make the entry look changed on the next run.
    assert site.fetch(dict(site.fetch().listed)).changed == []


def test_no_names_are_kept(site: FakePalomar) -> None:
    for raw in site.fetch().changed:
        for hidden in ("[redacted]", "owner-", "[left out]", "repository", "formalization.yaml"):
            assert hidden not in raw.text


def test_unchanged_entries_are_not_kept_again(site: FakePalomar) -> None:
    first = site.fetch()
    before = len(site.requests)
    second = site.fetch(dict(first.listed))
    assert second.listed == first.listed
    assert second.changed == []
    assert not [r for r in site.requests[before:] if r.url.path.startswith("/entries/")]


def test_a_new_version_is_a_change(site: FakePalomar) -> None:
    known = dict(site.fetch().listed)
    site.entries[0]["version"] = 2
    assert [raw.source_id for raw in site.fetch(known).changed] == ["PALOMAR-2026-12-18-000181"]


def test_contributors_are_counted_by_repository_owner(site: FakePalomar) -> None:
    site.entries[1]["source"]["repository"] = site.entries[0]["source"]["repository"]
    listing = site.fetch()
    assert listing.contributors == 4
    assert credited(listing) == listing.contributors
    assert listing.contributor_history[date(2026, 8, 8)] == 1
    assert listing.contributor_history[date(2026, 12, 19)] == 4
    assert site.fetch({"palomar:x": "y"}).contributor_history == {}


def test_a_changing_registry_is_read_again(site: FakePalomar) -> None:
    site.conflicts = 1
    assert len(site.fetch().listed) == 5


def test_a_list_cut_short_stops_the_run(site: FakePalomar) -> None:
    site.total = 6
    with pytest.raises(RuntimeError, match="listed 5 entries"):
        site.fetch()
    starts = [r for r in site.requests if "cursor" not in r.url.params]
    assert len(starts) == palomar.LISTINGS


def test_requests_are_spaced(monkeypatch: pytest.MonkeyPatch, site: FakePalomar) -> None:
    pauses: list[float] = []
    monkeypatch.setattr(palomar, "sleep", pauses.append)
    site.fetch()
    to_palomar = [r for r in site.requests if r.url.host == "data.palomar-registry.org"]
    assert pauses == [palomar.PAUSE] * len(to_palomar)


def test_the_declaration_is_read_at_the_registered_commit(site: FakePalomar) -> None:
    site.fetch()
    assert len(site.asked_files) == 5
    assert ("owner-1/repository", f"{'0' * 40}:lean/formalization.yaml") in site.asked_files


def ai_of(listing: Listing) -> dict[str, list[str] | None]:
    return {
        r.source_id: r.ai_models for raw in listing.changed for r in palomar.to_records(SOURCE, raw)
    }


def test_a_project_that_is_gone_is_read_from_palomars_copy(site: FakePalomar) -> None:
    site.file, site.copy = None, DECLARED
    own = site.entries[0]["source"]
    site.entries[0]["preservation"] = {
        "repositories": [
            {"source_repository": "x/y", "commit": "1", "fork_repository": "PalomarArchive/other"},
            {
                "source_repository": own["repository"],
                "commit": own["commit"],
                "fork_repository": "PalomarArchive/copy",
            },
        ]
    }
    listing = site.fetch()
    found = ai_of(listing)
    assert found.pop(FIRST) == ["Claude Opus 5.5", "GPT-6", "Claude Code"]
    assert set(map(str, found.values())) == {"[]"}  # no file anywhere, which is not tried again
    assert [name for name, _ in site.asked_files if "Archive" in name] == ["PalomarArchive/copy"]
    assert site.fetch(dict(listing.listed)).changed == []


def test_a_long_run_says_how_far_it_is(
    site: FakePalomar, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    site.fetch()
    assert capsys.readouterr().err == ""
    monkeypatch.setattr(palomar, "PROGRESS", 3)
    site.fetch()
    assert capsys.readouterr().err.splitlines() == [
        f"palomar: {done} of 5 entries read" for done in (0, 3)
    ]


def test_records_are_read_three_at_a_time(
    site: FakePalomar, monkeypatch: pytest.MonkeyPatch
) -> None:
    lock, now, most = threading.Lock(), 0, 0
    request = palomar._request

    def counted(client: httpx.Client, path: str, **query: object) -> object:
        nonlocal now, most
        with lock:
            now += 1
            most = max(most, now)
        threading.Event().wait(0.02)
        try:
            return request(client, path, **query)
        finally:
            with lock:
                now -= 1

    monkeypatch.setattr(palomar, "_request", counted)
    assert len(site.fetch().changed) == 5
    assert most == palomar.RECORDS_AT_ONCE == 3


def test_entries_stored_before_are_read_once_more(site: FakePalomar) -> None:
    known = {k: (v or "").removesuffix(palomar.READ) for k, v in site.fetch().listed.items()}
    listing = site.fetch(known)
    assert len(listing.changed) == 5
    assert site.fetch(dict(listing.listed)).changed == []


def test_an_unread_declaration_is_tried_again(site: FakePalomar) -> None:
    site.unreadable = {"owner-1/repository"}
    listing = site.fetch()
    assert ai_of(listing)[FIRST] == []
    assert "1 of 5 projects" in listing.warnings[0]
    # Still unread: nothing is stored again. Then it can be read, and only it is.
    again = site.fetch(dict(listing.listed))
    assert again.changed == []
    assert again.listed == listing.listed
    site.unreadable = set()
    assert ai_of(site.fetch(dict(again.listed))) == {
        FIRST: ["Claude Opus 5.5", "GPT-6", "Claude Code"]
    }


@pytest.mark.parametrize("fails", ["records_fail", "github_fails"])
def test_an_entry_stored_before_waits_if_nothing_can_be_read(site: FakePalomar, fails: str) -> None:
    known = {k: (v or "").removesuffix(palomar.READ) for k, v in site.fetch().listed.items()}
    setattr(site, fails, True)
    before = len(site.requests)
    listing = site.fetch(known)
    assert listing.changed == []
    assert listing.listed == known
    assert "5 of 5 projects" in listing.warnings[-1]
    # After a few failures in a row, the other records are left alone.
    # Those with a shortened title are still asked for, as it must be whole to be stored.
    records = [
        r
        for r in site.requests[before:]
        if r.url.path.startswith("/entries/")
        and (fails == "github_fails" or SHORTENED not in r.url.path)
    ]
    assert len(records) == (palomar.FAILURES if fails == "records_fail" else 5)


@pytest.mark.parametrize(
    ("methods", "names"),
    [
        ("[{method: manual, tool_setup: Claude Dupont wrote the proofs}]", []),
        ("[{method: manual}, {method: agent, models: [GPT-6]}]", ["GPT-6"]),
        ("[{method: agent, framework: AI coding agents}]", [NOT_NAMED]),
        ("[{method: agent, tool_setup: Written with Codex and Lean 4}]", ["Codex"]),
        ("[{method: agent, models: [GPT-6], tool_setup: Checked with Codex}]", ["GPT-6"]),
        ("[{method: agent, models: [some-new-model]}]", [OTHER]),
        ("[{method: agent, models: [GPT-6, Codex], framework: Codex}]", ["GPT-6", "Codex"]),
        ("{method: agent, models: GPT-6}", ["GPT-6"]),
        ("[{method: agent, models: [{name: someone}, 5]}]", [NOT_NAMED]),
        ("[text]", []),
    ],
)
def test_declared_ai(methods: str, names: list[str]) -> None:
    text = f"automation:\n  methods: {methods}\n"
    assert palomar._declared_ai(text, Reader()) == names


@pytest.mark.parametrize(
    "text", [None, "", "a: [", "just text", "automation: none", "a: b\n" * 60_000]
)
def test_a_file_that_makes_no_sense_names_nothing(text: str | None) -> None:
    assert palomar._declared_ai(text, Reader()) == []
