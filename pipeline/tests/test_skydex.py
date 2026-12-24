"""Tests against real Skydex files; see fixtures/skydex/README.md."""

import json
import re
import subprocess
from dataclasses import replace
from datetime import UTC, date, datetime
from pathlib import Path
from urllib.parse import unquote

import httpx
import pytest

from pipeline.config import Source
from pipeline.github import Repository
from pipeline.github import added_by as read_added
from pipeline.records import Record
from pipeline.sources import skydex
from pipeline.sources.base import Listing, RawRecord
from pipeline.sources.skydex_tables import read_list

FIXTURES = Path(__file__).parent / "fixtures" / "skydex"
COMMIT = "421d13b8a97ed1d977744b28571dfb3789f436bf"
NOW = datetime(2026, 12, 19, 4, tzinfo=UTC)
SOURCE = Source(
    key="skydex",
    name="Skydex",
    adapter="skydex",
    field="astronomy",
    homepage="https://skydex.org",
    enabled=True,
    since=date(2026, 12, 9),
    settings={"repo": "macrogrants/skydex"},
)
WITHDRAWN = "elg-2-j141627"
BROKEN = "jwst-hst-muse-cool-j0335-1927"


class FakeGitHub:
    """Answers from the saved files, and remembers what was asked."""

    def __init__(self) -> None:
        self.requests: list[httpx.Request] = []
        self.files = {
            "findings": json.loads((FIXTURES / "findings.json").read_text()),
            "findings/followups": json.loads((FIXTURES / "followups.json").read_text()),
            "findings/code": json.loads((FIXTURES / "code.json").read_text()),
        }
        self.timestamps = json.loads((FIXTURES / "files/findings/_timestamps.json").read_text())
        self.topics = {
            "stars": ["gaia-blackout-420", "gaia-dr4-4046550789993469056"],
            "compact": [],
            "solar-system": ["2006-rh120-2020-cd3-minimoon-returns"],
            "extragalactic": ["fashi-zoa-465-galaxies", WITHDRAWN, BROKEN],
            "exoplanets": ["tic-203332157-mid-ir-excess"],
        }
        self.authors = ["someone", "Someone", "someone-else"]
        self.clones = 0
        # The files a clone can give, by path, and the patterns it was asked for.
        self.texts = {
            path.relative_to(FIXTURES / "files").as_posix(): path.read_text()
            for path in (FIXTURES / "files").rglob("*")
            if path.is_file()
        }
        self.patterns: list[str] = []
        self.client = httpx.Client(transport=httpx.MockTransport(self.answer))

    def answer(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if request.url.host == "skydex.org":
            return httpx.Response(200, text=self.page(request.url.path))
        path = unquote(request.url.path).removeprefix("/repos").removeprefix("/macrogrants/skydex/")
        if request.url.host == "raw.githubusercontent.com":
            commit, _, name = path.partition("/")
            if name.endswith("_timestamps.json"):
                return httpx.Response(200, json=self.timestamps)
            file = FIXTURES / "files" / name
            if commit != COMMIT:
                file = FIXTURES / "old" / commit / Path(name).name
            return httpx.Response(200, text=file.read_text())
        if path == "commits/HEAD":
            return httpx.Response(200, json={"sha": COMMIT})
        if path == "commits":
            return httpx.Response(200, text=(FIXTURES / "history.json").read_text())
        return httpx.Response(200, json=self.files[path.removeprefix(f"git/trees/{COMMIT}:")])

    def page(self, path: str) -> str:
        links = ["news", *(f"u/{name}" for name in self.authors)]
        if path.startswith("/t/"):
            links = ["news", *self.topics[path.removeprefix("/t/")]]
        return "".join(f'<a class="tile" href="/{link}">text</a>' for link in links)

    def fetch(self, known: dict[str, str | None] | None = None) -> Listing:
        return skydex.fetch(SOURCE, known or {}, self.client, NOW)

    def read_texts(self, repository: Repository, *patterns: str) -> dict[str, str]:
        """Stands in for the clone without history: the files that match the patterns."""
        assert repository.commit == COMMIT
        self.patterns += patterns
        wanted = re.compile("|".join(re.escape(p[1:]).replace(r"\*", "[^/]*") for p in patterns))
        return {path: text for path, text in self.texts.items() if wanted.fullmatch(path)}

    def add(self, source_id: str) -> None:
        """Add a finding with tables, from fixtures/skydex/tables/."""
        for name in ("findings", "findings/code"):
            entry = {"path": source_id, "type": "tree", "sha": f"{source_id}-1"}
            if name == "findings":
                entry |= {"path": f"{source_id}.md", "type": "blob"}
            self.files[name]["tree"].append(entry)
        self.timestamps["findings"][source_id] = {"at": "2026-12-18T10:00:00Z"}
        self.topics["stars"].append(source_id)
        for path in (FIXTURES / "tables" / source_id).iterdir():
            place = f"code/{source_id}/{path.name}" if path.suffix != ".md" else f"{source_id}.md"
            self.texts[f"findings/{place}"] = path.read_text()

    def added_by(self, repository: Repository, folder: str) -> dict[str, str]:
        """Stands in for the clone: the saved log of the commits that added the files."""
        self.clones += 1
        assert (repository.commit, folder) == (COMMIT, "findings")
        return read_added((FIXTURES / "added.log").read_text())


@pytest.fixture(autouse=True)
def no_clone(monkeypatch: pytest.MonkeyPatch) -> None:
    """Tests never clone: a test that needs the commits gives them through FakeGitHub."""

    def refuse(repository: Repository, folder: str) -> dict[str, str]:
        raise AssertionError("a test tried to clone")

    monkeypatch.setattr(Repository, "added_by", refuse)
    monkeypatch.setattr(Repository, "texts", refuse)


@pytest.fixture
def github(monkeypatch: pytest.MonkeyPatch) -> FakeGitHub:
    fake = FakeGitHub()
    monkeypatch.setattr(Repository, "added_by", lambda repo, folder: fake.added_by(repo, folder))
    monkeypatch.setattr(
        Repository, "texts", lambda repo, *patterns: fake.read_texts(repo, *patterns)
    )
    return fake


@pytest.fixture
def records(github: FakeGitHub) -> dict[str, Record]:
    return {
        r.source_id: r for raw in github.fetch().changed for r in skydex.to_records(SOURCE, raw)
    }


def test_findings_and_follow_ups_are_found(records: dict[str, Record]) -> None:
    kinds = [r.kind for r in records.values()]
    # Templates, the timestamps and Markdown files inside code folders are not records.
    assert (kinds.count("result"), kinds.count("follow_up")) == (7, 1)


def test_finding(records: dict[str, Record]) -> None:
    assert records["gaia-blackout-420"] == Record(
        record_id="skydex:gaia-blackout-420",
        source="skydex",
        source_id="gaia-blackout-420",
        url="https://skydex.org/gaia-blackout-420",
        title="Star that lost 94% of its light for 135 days",
        field="astronomy",
        subfield="Stars and transients",
        kind="result",
        identifiers=["Gaia DR4 420785642573832576"],
        ai_models=[],
        published_at=datetime(2026, 12, 9, 4, 55, 6, tzinfo=UTC),
        fetched_at=NOW,
        fingerprint=records["gaia-blackout-420"].fingerprint,
    )


def test_follow_up_points_to_its_finding(records: dict[str, Record]) -> None:
    follow_up = records["2006-rh120-2020-cd3-minimoon-returns/capture-frame-check"]
    assert follow_up.parent_id == "skydex:2006-rh120-2020-cd3-minimoon-returns"
    assert follow_up.url.endswith(
        "/2006-rh120-2020-cd3-minimoon-returns#followup-capture-frame-check"
    )


def test_batch_is_one_record_with_its_size(records: dict[str, Record]) -> None:
    assert records["fashi-zoa-465-galaxies"].batch_size == 465


def test_title_is_the_heading_of_the_page(records: dict[str, Record]) -> None:
    # Skydex shows short_description as the heading, above name and title.
    assert records["gaia-dr4-4046550789993469056"].title.startswith("Sole isolated (nbr5=0")
    assert records["2006-rh120-2020-cd3-minimoon-returns"].title.startswith(
        "The first two asteroids ever seen orbiting Earth"
    )
    # Without one, the name is the title.
    assert records["jwst-hst-muse-cool-j0335-1927"].title.startswith("COOL J0335-1927")


def test_a_withdrawal_in_the_heading_is_not_kept(records: dict[str, Record]) -> None:
    title = records["elg-2-j141627"].title
    assert title.startswith("Mid-IR source offset 2.0-3.1")
    assert "withdrawn" not in title.lower()


def test_identifiers_hold_no_links_to_accounts() -> None:
    given = [
        "ELG-1 to ELG-35 (Skydex, someone; github.com/someone/elg)",
        "NGC 1 [https://skydex.org/u/someone]",
        "https://github.com/someone/code",
        "M 31 (Andromeda)",
    ]
    assert skydex._identifiers(given) == ["ELG-1 to ELG-35", "NGC 1", "M 31 (Andromeda)"]
    assert skydex._identifiers({"tic": 5, "code": "github.com/someone/x"}) == ["tic: 5"]


def test_identifiers_given_by_catalogue(records: dict[str, Record]) -> None:
    identifiers = records["tic-203332157-mid-ir-excess"].identifiers
    assert identifiers[:2] == ["gaia_dr3: 3507313007364356608", "tic: 203332157"]


def test_withdrawal_is_dated_from_the_history(records: dict[str, Record]) -> None:
    record = records[WITHDRAWN]
    assert record.status == "withdrawn"
    assert record.withdrawn_at == datetime(2026, 12, 12, 23, 4, 12, tzinfo=UTC)


def test_malformed_header_is_read_and_reported(github: FakeGitHub) -> None:
    listing = github.fetch()
    (raw,) = [raw for raw in listing.changed if raw.source_id == BROKEN]
    (record,) = skydex.to_records(SOURCE, raw)
    assert record.title.startswith("COOL J0335-1927")
    assert record.identifiers == ["COOL J0335-1927"]
    assert listing.warnings == [f"{BROKEN}: the header is malformed, read as far as possible"]


def test_only_changes_are_downloaded(github: FakeGitHub) -> None:
    known = github.fetch().listed
    github.requests.clear()
    edited = known | {"skydex:gaia-blackout-420": "an older version"}
    listing = github.fetch(edited)
    assert [raw.source_id for raw in listing.changed] == ["gaia-blackout-420"]
    assert listing.listed == known
    # The newest commit, three folders, the timestamps and six pages of the site. The findings
    # come from a clone.
    assert len(github.requests) == 11


def test_record_without_a_time_waits_for_the_next_run(github: FakeGitHub) -> None:
    del github.timestamps["findings"]["gaia-blackout-420"]
    listing = github.fetch()
    assert "skydex:gaia-blackout-420" not in listing.listed
    assert any("no publication time yet" in warning for warning in listing.warnings)
    # One that we already have is kept as it was.
    listing = github.fetch({"skydex:gaia-blackout-420": "an older version"})
    assert listing.listed["skydex:gaia-blackout-420"] == "an older version"


def test_finding_that_moves_to_another_area_is_a_change(github: FakeGitHub) -> None:
    known = github.fetch().listed
    github.topics["stars"].remove("gaia-blackout-420")
    github.topics["compact"].append("gaia-blackout-420")
    (raw,) = github.fetch(known).changed
    assert (raw.source_id, raw.subfield) == ("gaia-blackout-420", "Compact objects")


def test_changed_topic_pages_are_an_error(github: FakeGitHub) -> None:
    github.topics["extragalactic"] = []
    with pytest.raises(RuntimeError, match="only 4 of 7 findings"):
        github.fetch()


def test_contributors_are_counted_once(github: FakeGitHub) -> None:
    assert github.fetch().contributors == 2


def test_every_file_is_read_for_its_accounts_even_if_unchanged(github: FakeGitHub) -> None:
    github.texts = {
        "findings/gaia-blackout-420.md": '---\nauthor: "One (@One), Two (@two)"\n---\n',
        "findings/elg-2-j141627.md": "---\ndiscoverer: No Account\n---\n",
        "findings/not-listed.md": '---\nauthor: "@three"\n---\n',
    }
    known = dict(github.fetch().listed)
    listing = github.fetch(known)
    assert listing.changed == []
    assert listing.credits == {"skydex:gaia-blackout-420": ("one", "two")}


def test_unreadable_files_do_not_stop_the_run(
    github: FakeGitHub, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fail(repository: Repository, *folders: str) -> dict[str, str]:
        raise subprocess.CalledProcessError(128, "git")

    monkeypatch.setattr(Repository, "texts", fail)
    listing = github.fetch()
    assert listing.credits == {} and listing.listed
    assert "skydex:gaia-blackout-420" in {f"skydex:{raw.source_id}" for raw in listing.changed}
    assert any("returning submitters stay as before" in w for w in listing.warnings)


def test_changed_authors_page_gives_no_number(github: FakeGitHub) -> None:
    github.authors = []
    listing = github.fetch()
    assert listing.contributors is None
    assert any("authors page" in warning for warning in listing.warnings)


def test_contributor_history_counts_accounts_from_their_first_day() -> None:
    def raw(day: int, credit: str) -> RawRecord:
        return RawRecord(
            source_id=str(day),
            text=f"---\n{credit}\n---\n",
            fingerprint="",
            published_at=datetime(2026, 12, day, tzinfo=UTC),
            fetched_at=NOW,
        )

    files = [
        raw(18, 'author: "One (@one)"'),
        raw(16, 'discoverer: "One (@One), Two (@two)"'),
        raw(17, "discoverer: No Account"),
    ]
    history = skydex._contributor_history(files, NOW)
    assert history == {
        date(2026, 12, 16): 2,
        date(2026, 12, 17): 2,
        date(2026, 12, 18): 2,
        date(2026, 12, 19): 2,
    }


def test_incomplete_list_of_files_is_an_error(github: FakeGitHub) -> None:
    github.files["findings"]["truncated"] = True
    with pytest.raises(RuntimeError, match="cut the list"):
        github.fetch()


def test_token_is_only_sent_to_the_api(github: FakeGitHub, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GITHUB_TOKEN", "test-token")
    github.fetch()
    sent_to = {r.url.host for r in github.requests if "Authorization" in r.headers}
    assert sent_to == {"api.github.com"}


def test_declared_ai_comes_from_the_credit_lines_only() -> None:
    header = {
        "discoverer": "Ann Lee (@ann), with Claude (Anthropic)",
        "provenance": {"found_by": "Ann Lee with AI agents (Antigravity / Gemini, Codex)"},
        "short_description": "Seen with Gemini/GMOS and Claude Code",  # not a credit line
    }
    assert skydex._declared_ai(header) == ["Claude", "Anthropic", "Antigravity", "Gemini", "Codex"]
    assert skydex._declared_ai({"discoverer": "Ann Lee (@ann)"}) == []
    assert skydex._declared_ai({"found_by": "@x, with Muse Ember 1.1 (AI agent)"}) == [
        "AI, not named"
    ]


def test_declared_ai_from_the_commit_that_added_the_file(records: dict[str, Record]) -> None:
    # A later commit names another model; only the one that added the file counts.
    assert records["fashi-zoa-465-galaxies"].ai_models == ["Claude Opus 5.5"]
    # Its trailers name a tool and a person; only the tool is kept.
    assert records["gaia-dr4-4046550789993469056"].ai_models == ["Claude Code"]
    assert records["2006-rh120-2020-cd3-minimoon-returns"].ai_models == []


def test_commits_are_read_only_when_files_change(github: FakeGitHub) -> None:
    first = github.fetch()
    assert github.clones == 1
    github.fetch(dict(first.listed))
    assert github.clones == 1


def test_unreadable_commits_leave_the_credit_lines(
    github: FakeGitHub, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fail(repository: Repository, folder: str) -> dict[str, str]:
        raise subprocess.CalledProcessError(128, "git")

    monkeypatch.setattr(Repository, "added_by", fail)
    listing = github.fetch()
    assert any("commits could not be read" in warning for warning in listing.warnings)
    assert len(listing.changed) == 8


def test_trailers_are_read_from_the_oldest_adding_commit() -> None:
    added = read_added((FIXTURES / "added.log").read_text())
    assert added["findings/fashi-zoa-465-galaxies.md"].startswith("Co-Authored-By: Claude Opus 5.5")
    assert added["findings/gaia-blackout-420.md"] == ""
    assert "Generated with" in added["findings/gaia-dr4-4046550789993469056.md"]


def test_agent_trailers_are_read() -> None:
    log = (
        "\x00Add [left out]\n\nAgent-Model: gpt-6.3-astra\nAgent-Platform: Codex App\n"
        "Agent-Billing: subscription\n\x01\n\nfindings/a.md\n"
        "\x00Add [left out]\n\nAuthored-by: agy (Antigravity)\n\x01\n\nfindings/b.md\n"
    )
    added = read_added(log)
    assert skydex._declared_ai({}, added["findings/a.md"]) == ["gpt-6.3-astra", "Codex"]
    assert skydex._declared_ai({}, added["findings/b.md"]) == ["Antigravity"]
    assert "Billing" not in added["findings/a.md"]


def test_position_of_the_object(records: dict[str, Record]) -> None:
    assert records["tic-203332157-mid-ir-excess"].position == [198.412502, -19.634674]
    # Some findings write `ra` and `dec` rather than `ra_deg` and `dec_deg`.
    assert records["gaia-dr4-4046550789993469056"].position == [278.74895, -31.94278]
    assert records["gaia-blackout-420"].position is None


def test_objects_of_a_batch_come_from_its_table(records: dict[str, Record]) -> None:
    assert records["fashi-zoa-465-galaxies"].objects == [
        [0.23407, 48.82615],
        [1.13198, 48.79303],
        [2.41333, 53.73668],
    ]
    # A finding that is not a batch has no table read, even with a code folder.
    assert records["tic-203332157-mid-ir-excess"].objects == []


def test_tables_are_read_only_for_batches(github: FakeGitHub) -> None:
    github.fetch()
    tables = [p for p in github.patterns if p.startswith("/findings/code/")]
    assert {p.split("/")[3] for p in tables} == {"fashi-zoa-465-galaxies"}
    # Its list is in the usual table, so its other tables are not downloaded.
    assert not any("*" in p for p in tables)


def test_a_changed_code_folder_is_a_change(github: FakeGitHub) -> None:
    known = github.fetch().listed
    github.files["findings/code"]["tree"][0]["sha"] = "changed"
    changed = [raw.source_id for raw in github.fetch(known).changed]
    assert changed == ["fashi-zoa-465-galaxies"]


def test_names_of_a_batchs_objects(records: dict[str, Record]) -> None:
    assert records["fashi-zoa-465-galaxies"].object_names == [
        "FASHI J000056.18+484934.1",
        "FASHI J000431.68+484734.9",
        "FASHI J000939.20+534412.0",
    ]


def test_tables_of_another_name_are_downloaded_when_needed(github: FakeGitHub) -> None:
    key = "rubin-lsstcam-28-alerce-tns-transients"
    others = ("roman-pfac-edfs-z7-dropout-candidates", "vultur-tidal-dark-companion-candidates")
    for source_id in (key, *others):
        github.add(source_id)
    raws = {raw.source_id: raw for raw in github.fetch().changed}
    for source_id in (key, *others):
        assert f"/findings/code/{source_id}/*.csv" in github.patterns
        assert raws[source_id].tables == tables(source_id)
    (record,) = skydex.to_records(SOURCE, raws[key])
    assert len(record.objects) == len(record.object_names) == record.batch_size == 28
    assert (record.objects[0], record.object_names[0]) == ([7.703758, -45.182822], "AT 2026aood")


def test_tables_of_a_null_result_are_not_read(github: FakeGitHub) -> None:
    key = "eso-espresso-harps-40star-laser-limits"
    github.add(key)
    (raw,) = [raw for raw in github.fetch().changed if raw.source_id == key]
    assert not any(key in pattern for pattern in github.patterns)
    # Nor would they be used: the table fits in every other way.
    (record,) = skydex.to_records(SOURCE, replace(raw, tables=tables(key)))
    assert record.batch_size == 40 and record.objects == []
    text = raw.text.replace("claim_type: null-result", "claim_type: measurement")
    (record,) = skydex.to_records(SOURCE, replace(raw, text=text, tables=tables(key)))
    assert len(record.objects) == 40


@pytest.mark.parametrize(
    ("claim_type", "read"),
    [
        ("null-result", False),
        ("Null Result", False),
        ("null_result", False),
        ("null result (blind search)", False),
        ("new discovery", True),
        ("confirmations, refinements and nulls", True),
        (None, True),
    ],
)
def test_null_results_are_recognised(claim_type: str | None, read: bool) -> None:
    assert skydex._lists_objects({"batch_count": 12, "claim_type": claim_type}) is read


def test_what_a_finding_claims_is_not_stored(records: dict[str, Record]) -> None:
    assert "new discovery" not in str(records["fashi-zoa-465-galaxies"])


def test_only_batches_are_read_again_when_more_is_read_from_tables(
    github: FakeGitHub, monkeypatch: pytest.MonkeyPatch
) -> None:
    now = github.fetch().listed
    current = skydex.READ_TABLES
    monkeypatch.setattr(skydex, "READ_TABLES", "newer")
    assert [raw.source_id for raw in github.fetch(now).changed] == ["fashi-zoa-465-galaxies"]
    # Records stored before tables had a version of their own.
    before = {key: (value or "").removesuffix(f":{current}") for key, value in now.items()}
    monkeypatch.setattr(skydex, "READ_TABLES", current)
    assert [raw.source_id for raw in github.fetch(before).changed] == ["fashi-zoa-465-galaxies"]


def test_unreadable_files_or_tables_leave_batches_as_they_are(
    github: FakeGitHub, monkeypatch: pytest.MonkeyPatch
) -> None:
    now = dict(github.fetch().listed)
    key = "skydex:fashi-zoa-465-galaxies"

    def fail(repository: Repository, *patterns: str) -> dict[str, str]:
        raise subprocess.CalledProcessError(128, "git")

    monkeypatch.setattr(Repository, "texts", fail)
    # Nothing changed, so nothing is read again.
    assert github.fetch(now).changed == []
    # A changed batch waits, with what we hold of it, and a new one is not listed yet.
    listing = github.fetch(now | {key: "an older version"})
    assert listing.changed == [] and listing.listed[key] == "an older version"
    listing = github.fetch()
    assert key not in listing.listed and len(listing.changed) == 7
    assert any("1 batches wait for the next run" in w for w in listing.warnings)


def tables(source_id: str) -> dict[str, str]:
    folder = FIXTURES / "tables" / source_id
    return {p.name: p.read_text() for p in folder.iterdir() if p.suffix != ".md"}


def header(source_id: str) -> dict:
    return skydex._header((FIXTURES / "tables" / source_id / "finding.md").read_text())


def test_several_tables_of_the_same_objects() -> None:
    key = "vultur-tidal-dark-companion-candidates"
    objects, names = read_list(tables(key), 31, header(key))
    assert len(objects) == len(names) == 31
    # Both name every object, so the first by name is read: its rows are in another order.
    assert objects[0] == [349.28251800779896, 56.46751449418161]
    # The column says only `source_id`: the finding's identifiers give the release.
    assert names[0] == "Gaia DR4 2009208966914852096"


def test_a_table_of_controls_is_not_the_list() -> None:
    key = "roman-pfac-edfs-z7-dropout-candidates"
    objects, names = read_list(tables(key), 10, header(key))
    assert objects[0] == [263.10321577614764, 73.02306652975341]
    assert names[0] == "Roman J173224.7+730123"
    # Without that word, two tables hold different objects, and nothing says which to take.
    renamed = {name.replace("controls", "others"): text for name, text in tables(key).items()}
    assert read_list(renamed, 10, header(key)) == ([], [])


def test_a_table_of_observations_is_not_the_list() -> None:
    # 17 objects, and by chance 17 observations of one of them.
    key = "mpc-itf-trojans-centaur-2026-12-11"
    assert read_list(tables(key), 17, header(key)) == ([], [])
    unnoticed = {name: text.replace("obsTime", "time") for name, text in tables(key).items()}
    assert read_list(unnoticed, 17, header(key))[0]


def rows(count: int, first: int = 0) -> str:
    return "ra,dec\n" + "".join(f"{i},5\n" for i in range(first, first + count))


@pytest.mark.parametrize(
    ("given", "batch", "count"),
    [
        ({"found.csv": rows(10)}, 10, 10),
        # Under 10 rows, or not as many as the batch.
        ({"found.csv": rows(9)}, 9, 0),
        ({"found.csv": rows(11)}, 12, 0),
        ({"found.csv": rows(13)}, 12, 0),
        # The usual names keep their own rule.
        ({"catalog.csv": rows(3)}, 9, 3),
        ({"positions.csv": rows(11)}, 12, 11),
        ({"catalog.csv": rows(13)}, 12, 0),
        # A usual table that holds the searched sample leaves the choice to the others.
        ({"catalog.csv": rows(13), "found.csv": rows(12)}, 12, 12),
        ({"catalog.csv": rows(12), "found.csv": rows(12, first=100)}, 12, 12),
        # Repeats are counted as rows, then kept once.
        ({"found.csv": rows(10) + "3,5\n3,5\n"}, 12, 10),
        ({"found.csv": rows(10) + "3,5\n3,5\n"}, 10, 0),
        ({"catalog.csv": rows(2) + "1,5\n"}, 3, 2),
        # Several that fit, with the same objects or not.
        ({"a.csv": rows(12), "b.csv": rows(11) + ",\n"}, 12, 12),
        ({"a.csv": rows(12), "b.csv": rows(12, first=1)}, 12, 0),
        # No position columns.
        ({"found.csv": "ra_error,dec_error\n" + "0.1,0.2\n" * 12}, 12, 0),
        ({"found.csv": "name,mag\n" + "a,3\n" * 12}, 12, 0),
        ({}, 12, 0),
    ],
)
def test_which_table_is_read(given: dict[str, str], batch: int, count: int) -> None:
    assert len(read_list(given, batch, {})[0]) == count


@pytest.mark.parametrize(
    ("table", "text", "objects"),
    [
        ("catalog.csv", "name,RAJ2000,DEJ2000\na,10,-5\nb,20,5\n", [[10.0, -5.0], [20.0, 5.0]]),
        ("catalog.psv", "id|ra_deg|dec_deg\n# note\na|10|-5\n", [[10.0, -5.0]]),
        ("catalog.tsv", "ra\tdec\n10\t-5\n12:00:00\t-5\n400\t1\n", [[10.0, -5.0]]),
    ],
)
def test_positions_from_tables(table: str, text: str, objects: list[list[float]]) -> None:
    assert read_list({table: text}, 3, {}) == (objects, [])


GAIA = "2009208966914852096"


@pytest.mark.parametrize(
    ("columns", "values", "name"),
    [
        ("name", "V* AB Cyg", None),
        ("name", "TYC 8158-1607-1", "TYC 8158-1607-1"),
        ("iau_name", "AT 2019eve (Gaia19bti)", "AT 2019eve"),
        ("designation", "J100953.97+270220.7", "J100953.97+270220.7"),
        ("eRASS1", "1eRASS J062632.1-694511", "1eRASS J062632.1-694511"),
        ("gaia_dr3_source_id", GAIA, f"Gaia DR3 {GAIA}"),
        ("gaia_dr4", f"Gaia DR4 {GAIA}", f"Gaia DR4 {GAIA}"),
        ("gaia_dr3_source_id", "0", None),
        ("dr4_source_id", GAIA, f"Gaia DR4 {GAIA}"),
        ("dr4_source_id", "12345", None),  # not a Gaia number
        ("dr4_id", GAIA, None),  # could be any survey's
        ("source_id", GAIA, None),  # no release
        ("source_id,tic", f"{GAIA},350733750", "TIC 350733750"),
        ("tic", "TIC 278540265", "TIC 278540265"),
        ("toi", "TOI 4289.01", "TOI 4289.01"),
        ("TARGETID", "39627753808467276", "DESI 39627753808467276"),
        ("name,tic", "S03,12", "TIC 12"),  # a label made up for the finding
        ("name,host", "S03,HD 188559", None),
        # Never a grade, a verdict or a person.
        ("tier,grade,class,verdict,status", "Gold,A,TIC 1,KEEP,TIC 2", None),
        ("name", "Tier 1 candidate", None),
        ("discoverer,author", "TIC 3,TIC 4", None),
    ],
)
def test_names_from_tables(columns: str, values: str, name: str | None) -> None:
    text = f"ra,dec,{columns}\n10,-5,{values}\n"
    assert read_list({"catalog.csv": text}, 1, {})[1] == ([name] if name else [])


def test_the_release_of_bare_gaia_numbers_is_never_guessed() -> None:
    def names(**header: object) -> list[str | None]:
        text = f"ra,dec,source_id\n10,-5,{GAIA}\n"
        return read_list({"catalog.csv": text}, 1, header)[1]

    assert names(identifiers=[f"Gaia DR4 {GAIA}"]) == [f"Gaia DR4 {GAIA}"]
    # A release alone, another star's number, two releases, or mostly another release.
    assert names(claim="From Gaia DR4") == []
    assert names(identifiers=["Gaia DR4 1111111111111111111"]) == []
    assert names(identifiers=[f"Gaia DR4 {GAIA}", f"Gaia DR3 {GAIA}"]) == []
    assert names(identifiers=[f"Gaia DR3 {GAIA}"], claim="DR4 orbits", data="DR4") == []


def test_objects_without_a_name_keep_their_place() -> None:
    text = "ra,dec,tic\n1,1,\n2,2,5\n1,1,7\n3,3,\n"
    objects, names = read_list({"catalog.csv": text}, 4, {})
    assert objects == [[1.0, 1.0], [2.0, 2.0], [3.0, 3.0]]
    assert names == ["TIC 7", "TIC 5", None]
