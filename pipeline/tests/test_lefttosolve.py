"""Tests against real Left to Solve answers; see fixtures/lefttosolve/README.md."""

import gzip
import json
from datetime import UTC, date, datetime
from pathlib import Path

import httpx
import pytest

from pipeline import github
from pipeline.config import Source
from pipeline.records import Record
from pipeline.sources import lefttosolve
from pipeline.sources.base import Listing
from pipeline.tests.factory import credited

FIXTURES = Path(__file__).parent / "fixtures" / "lefttosolve"
NOW = datetime(2026, 12, 19, 4, tzinfo=UTC)
SOURCE = Source(
    key="lefttosolve",
    name="Left to Solve",
    adapter="lefttosolve",
    field="mathematics",
    homepage="https://lefttosolve.com",
    enabled=True,
)
REDUCTION = "Erdos940.erdos_940.variants.three_powerful"
STEP = "Erdos559.erdos_559.variants.draganic_petrova.R2.H2.R2.H2"
OPEN_STEP = "Erdos99.erdos_99.R3.H3.R1.H2.R2.H1"
COMMIT = "0" * 40


class FakeLeftToSolve:
    """Answers from the saved list, and remembers what was asked."""

    def __init__(self) -> None:
        self.data = json.loads((FIXTURES / "solved.json").read_text())
        self.github = (FIXTURES / "pull_requests.json").read_text()
        # The catalogue's files, by path in Left to Solve's repository.
        self.catalogue = {
            path.relative_to(FIXTURES / "catalogue").as_posix(): path.read_bytes()
            for path in (FIXTURES / "catalogue").rglob("*.json*")
        }
        self.requests: list[httpx.Request] = []
        self.catalogue_requests: list[httpx.Request] = []
        self.client = httpx.Client(transport=httpx.MockTransport(self.answer))

    def answer(self, request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        repository = f"{github.API}/repos/{lefttosolve.CATALOGUE}/commits/HEAD"
        raw = f"{github.RAW}/{lefttosolve.CATALOGUE}/{COMMIT}/"
        if url == repository or url.startswith(raw):
            self.catalogue_requests.append(request)
            if url == repository:
                return httpx.Response(200, json={"sha": COMMIT})
            assert "Authorization" not in request.headers
            return httpx.Response(200, content=self.catalogue[url.removeprefix(raw)])
        self.requests.append(request)
        if str(request.url) == github.GRAPHQL:
            assert request.headers["Authorization"] == "Bearer test-token"
            assert b"number: 34621" in request.content
            return httpx.Response(200, text=self.github)
        assert str(request.url) == lefttosolve.SOLVED
        return httpx.Response(200, json=self.data)

    def fetch(self, known: dict[str, str | None] | None = None) -> Listing:
        return lefttosolve.fetch(SOURCE, known or {}, self.client, NOW)


@pytest.fixture
def site(monkeypatch: pytest.MonkeyPatch) -> FakeLeftToSolve:
    monkeypatch.setenv("GITHUB_TOKEN", "test-token")
    return FakeLeftToSolve()


def records(listing: Listing) -> dict[str, Record]:
    return {r.source_id: r for raw in listing.changed for r in lefttosolve.to_records(SOURCE, raw)}


def test_every_proof_is_listed_from_one_request(site: FakeLeftToSolve) -> None:
    listing = site.fetch()
    assert len(listing.listed) == 9
    assert len(listing.changed) == 9
    # The list, and one query for the pull request of the one reduction.
    assert len(site.requests) == 2


def test_proof_becomes_a_result(site: FakeLeftToSolve) -> None:
    record = records(site.fetch())["oeis-a068780"]
    assert record.record_id == "lefttosolve:oeis-a068780"
    assert record.kind == "result"
    assert record.url == "https://lefttosolve.com/p/oeis-a068780"
    assert record.title.startswith("A068780: Composite numbers n such that")
    assert record.subfield == "OEIS"
    assert record.identifiers == ["OEIS: A068780"]
    assert record.published_at is not None
    assert record.published_at.replace(second=0, microsecond=0) == datetime(
        2026, 12, 19, 2, 53, tzinfo=UTC
    )


def test_step_is_a_follow_up_of_its_problem(site: FakeLeftToSolve) -> None:
    found = records(site.fetch())
    step = found[STEP]
    assert step.kind == "follow_up"
    assert step.parent_id == "lefttosolve:Erdos559.erdos_559.variants.draganic_petrova"
    assert step.parent_id in {f"lefttosolve:{i}" for i in found}
    assert step.identifiers == ["Erdős problem: 559"]


def test_step_of_an_open_problem_points_to_it(site: FakeLeftToSolve) -> None:
    step = records(site.fetch())[OPEN_STEP]
    assert step.kind == "follow_up"
    assert step.parent_id == "lefttosolve:Erdos99.erdos_99"
    assert step.subfield == "Erdős problems"


@pytest.mark.parametrize(
    ("problem_id", "area", "identifiers"),
    [
        ("mo-38179", "MathOverflow", ["MathOverflow: 38179"]),
        ("OeisA79727.conjecture1", "OEIS", ["OEIS: A079727"]),
        ("Arxiv.2001.02665.kotzig_conjecture_large", "arXiv papers", ["arXiv: 2001.02665"]),
        ("opg-unions-of-triangle-free-graphs", "Other", []),
    ],
)
def test_area_and_identifiers_come_from_the_id(
    site: FakeLeftToSolve, problem_id: str, area: str, identifiers: list[str]
) -> None:
    record = records(site.fetch())[problem_id]
    assert record.subfield == area
    assert record.identifiers == identifiers


def test_other_origins() -> None:
    assert lefttosolve._area("mse-1463216") == "Mathematics Stack Exchange"
    assert lefttosolve._identifiers("mse-1463216") == ["Mathematics Stack Exchange: 1463216"]
    assert lefttosolve._identifiers("erdos-432") == ["Erdős problem: 432"]
    assert lefttosolve._identifiers("arxiv-1812.02032") == ["arXiv: 1812.02032"]


def test_a_corrected_problem_keeps_its_origin_and_subjects() -> None:
    assert lefttosolve._identifiers("mo-395373-c2") == ["MathOverflow: 395373"]
    assert lefttosolve._identifiers("oeis-a243677-c3") == ["OEIS: A243677"]
    proofs = [
        {"id": "mo-395373-c2", "step": False},
        {"id": "mo-395373-c2.R1.H1", "step": True},
        {"id": "opg-graphs-without-c4", "step": False},
    ]
    catalogue = {
        "mo-395373": ["General Topology"],
        "opg-graphs-without": ["Group Theory"],
        "opg-graphs-without-c4": ["Combinatorics"],  # its own id comes first
    }
    lefttosolve._add_subjects(proofs, catalogue)
    subjects = [["General Topology"], ["General Topology"], ["Combinatorics"]]
    assert [p["subjects"] for p in proofs] == subjects


def test_a_proof_ending_like_a_step_stays_itself() -> None:
    # Only the parts after the problem are dropped, never the whole id.
    assert lefttosolve._problem("R2") == "R2"
    assert lefttosolve._problem("Erdos503.erdos_503.variants.R2") == "Erdos503.erdos_503.variants"


def test_nothing_about_people_or_reviews_is_kept(site: FakeLeftToSolve) -> None:
    for raw in site.fetch().changed:
        # A reduction also keeps the link to its pull request, to read the AI from it.
        kept = {"id", "title", "accepted", "step", "ai", "subjects"}
        assert set(json.loads(raw.text)) - {"pull"} == kept
        assert "account-" not in raw.text


def test_unchanged_proofs_are_not_kept_again(site: FakeLeftToSolve) -> None:
    first = site.fetch()
    site.data["solved"][0]["title"] = "A068780: changed"
    site.data["solved"][1]["points"] = 99  # not kept, so not a change
    again = site.fetch(first.listed)
    assert [raw.source_id for raw in again.changed] == ["oeis-a068780"]
    assert again.contributor_history == {}


def test_contributors_are_counted_by_account(site: FakeLeftToSolve) -> None:
    listing = site.fetch()
    assert listing.contributors == 8
    assert credited(listing) == listing.contributors
    history = listing.contributor_history
    assert min(history) == date(2026, 11, 29)
    assert history[date(2026, 11, 29)] == 1
    assert history[date(2026, 12, 19)] == 8


def test_a_short_list_is_refused(site: FakeLeftToSolve) -> None:
    site.data["count"] = 10
    with pytest.raises(ValueError, match="listed 9 proofs, but Left to Solve reports 10"):
        site.fetch()


def test_a_repeated_proof_is_refused(site: FakeLeftToSolve) -> None:
    site.data["solved"].append(site.data["solved"][0])
    site.data["count"] = 10
    with pytest.raises(ValueError, match="listed 10 proofs"):
        site.fetch()


def test_declared_ai_keeps_known_names_only(site: FakeLeftToSolve) -> None:
    found = {
        r.source_id: r for raw in site.fetch().changed for r in lefttosolve.to_records(SOURCE, raw)
    }
    assert found["oeis-a068780"].ai_models == ["codex"]  # model "unlisted" says nothing
    assert found["mo-38179"].ai_models == ["Gemini-4", "antigravity"]
    assert found["Arxiv.2001.02665.kotzig_conjecture_large"].ai_models == []
    # The account after the tool's name is not kept.
    assert found["Erdos99.erdos_99.R3.H3.R1.H2.R2.H1"].ai_models == ["claude-opus-5-5", "codex"]


def test_reduction_names_the_ai_of_its_pull_request(site: FakeLeftToSolve) -> None:
    assert records(site.fetch())[REDUCTION].ai_models == ["gpt-6", "codex"]


def test_reduction_is_not_read_again(site: FakeLeftToSolve) -> None:
    first = site.fetch()
    again = site.fetch(dict(first.listed))
    assert again.changed == []
    assert len(site.requests) == 3  # two the first time, the list the second


def test_unreadable_pull_request_is_read_on_the_next_run(
    site: FakeLeftToSolve, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("GITHUB_TOKEN")
    first = site.fetch()
    assert any("could not be read" in warning for warning in first.warnings)
    assert records(first)[REDUCTION].ai_models == []
    monkeypatch.setenv("GITHUB_TOKEN", "test-token")
    again = site.fetch(dict(first.listed))
    assert [raw.source_id for raw in again.changed] == [REDUCTION]
    assert records(again)[REDUCTION].ai_models == ["gpt-6", "codex"]


def github_error(kind: str, path: list[str] | None) -> str:
    """GitHub's answer when something went wrong inside it: still a 200, with a null for the pull
    request and the reason in `errors`. Same shape as a real answer seen on 2026-12-20."""
    error = {"type": kind, "message": "…"} | ({"path": path} if path else {})
    return json.dumps({"data": {"p0": {"pullRequest": None}} if path else None, "errors": [error]})


@pytest.mark.parametrize(
    ("kind", "path"), [("INTERNAL", ["p0", "pullRequest"]), ("RATE_LIMITED", None)]
)
def test_error_inside_the_answer_is_not_taken_for_no_ai(
    site: FakeLeftToSolve, kind: str, path: list[str] | None
) -> None:
    working = site.github
    site.github = github_error(kind, path)
    first = site.fetch()
    assert any("1 of 1 reductions' pull requests" in warning for warning in first.warnings)
    site.github = working
    again = site.fetch(dict(first.listed))
    assert [raw.source_id for raw in again.changed] == [REDUCTION]
    assert records(again)[REDUCTION].ai_models == ["gpt-6", "codex"]


def test_pull_request_that_is_gone_is_not_asked_for_again(site: FakeLeftToSolve) -> None:
    site.github = github_error("NOT_FOUND", ["p0", "pullRequest"])
    first = site.fetch()
    assert first.warnings == []
    assert records(first)[REDUCTION].ai_models == []
    assert site.fetch(dict(first.listed)).changed == []


def test_declared_lines_are_read_with_markdown() -> None:
    reader = lefttosolve.Reader()
    body = "**Agent:** `claude-code`\n- Model: claude-opus-5-5\nModel: gpt-6\n"
    assert lefttosolve._declared_in(body, reader) == ["claude-opus-5-5", "claude-code"]


def test_each_proof_has_the_subjects_of_its_problem(site: FakeLeftToSolve) -> None:
    found = records(site.fetch())
    assert found["oeis-a068780"].subjects == ["Number Theory"]  # from data/extra2.json
    assert found["mo-38179"].subjects == ["General Algebra"]  # from data/extra3.json.gz
    assert found["opg-unions-of-triangle-free-graphs"].subjects == ["Combinatorics"]
    assert found[REDUCTION].subjects == ["Number Theory"]  # from data/catalog.json


def test_a_step_has_the_subjects_of_its_problem(site: FakeLeftToSolve) -> None:
    found = records(site.fetch())
    assert found[STEP].subjects == ["Combinatorics"]
    assert found[OPEN_STEP].subjects == ["Convex & Discrete Geometry"]


def test_the_catalogue_is_read_in_five_requests_at_one_commit(site: FakeLeftToSolve) -> None:
    site.fetch()
    paths = [
        r.url.path.removeprefix(f"/{lefttosolve.CATALOGUE}/{COMMIT}/")
        for r in site.catalogue_requests
    ]
    assert paths[0].endswith("/commits/HEAD")
    assert sorted(paths[1:]) == sorted(site.catalogue)


def test_subjects_are_sorted_and_uncategorised_is_none(site: FakeLeftToSolve) -> None:
    catalogue = lefttosolve._catalogue(site.client)
    assert catalogue["BabaiSeressConjectures.babai_seress_conjecture"] == [
        "Combinatorics",
        "Computer Science",
        "Group Theory",
    ]
    assert catalogue["opg-rendezvous-on-a-line"] == []
    assert catalogue["mo-363120"] == []


def test_a_change_of_subjects_is_a_change(site: FakeLeftToSolve) -> None:
    first = site.fetch()
    rows = json.loads(gzip.decompress(site.catalogue["data/extra3.json.gz"]))
    rows["rows"][1][2] = ["Number Theory", "General Algebra"]
    site.catalogue["data/extra3.json.gz"] = gzip.compress(json.dumps(rows).encode())
    again = site.fetch(dict(first.listed))
    assert [raw.source_id for raw in again.changed] == ["mo-38179"]
    assert records(again)["mo-38179"].subjects == ["General Algebra", "Number Theory"]


def test_a_catalogue_that_matches_too_few_proofs_is_refused(site: FakeLeftToSolve) -> None:
    site.catalogue["data/catalog.json"] = b'{"problems": []}'
    with pytest.raises(ValueError, match="matched only 3 of 9 proofs"):
        site.fetch()


def test_subjects_of_an_unknown_shape_are_refused(site: FakeLeftToSolve) -> None:
    site.catalogue["data/extra.json"] = b'{"problems": [{"id": "x", "fields": "Combinatorics"}]}'
    with pytest.raises(ValueError, match="subjects of an unknown shape"):
        site.fetch()
