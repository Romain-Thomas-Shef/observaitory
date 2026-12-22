import json
from collections.abc import Iterator, Mapping
from datetime import datetime
from pathlib import Path

import httpx
import pytest

from pipeline.config import Source
from pipeline.records import Record
from pipeline.run import main
from pipeline.sources.base import Listing, RawRecord
from pipeline.store import load_runs, load_state, load_stored
from pipeline.tests.factory import record, utc

SOURCE = """
example:
  name: Example
  adapter: example
  field: astronomy
  homepage: https://example.org
  enabled: {enabled}
"""


def write(tmp_path: Path, text: str) -> Path:
    path = tmp_path / "sources.yaml"
    path.write_text(text, encoding="utf-8")
    return path


def test_all_skips_disabled_sources(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["--all"], write(tmp_path, SOURCE.format(enabled="false"))) == 0
    assert "nothing to do" in capsys.readouterr().out


def test_unknown_source_fails(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["--source", "nope"], write(tmp_path, "")) == 2
    assert "unknown source 'nope'" in capsys.readouterr().err


def test_source_without_adapter_fails(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["--all"], write(tmp_path, SOURCE.format(enabled="true")), tmp_path) == 1
    assert "no adapter 'example' yet" in capsys.readouterr().err


def test_bad_config_fails(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["--all"], write(tmp_path, "- example\n")) == 2
    assert "expected a mapping" in capsys.readouterr().err


class FakeAdapter:
    """A source whose content is a mapping of id to version."""

    def __init__(self, **content: str) -> None:
        self.content = content
        self.extra: dict[str, str | None] = {}
        self.unknown_ai: dict[str, int] = {}
        self.credits: dict[str, tuple[str, ...]] = {}

    def fetch(
        self, source: Source, known: Mapping[str, str | None], client: httpx.Client, now: datetime
    ) -> Listing:
        listed = {f"example:{key}": version for key, version in self.content.items()}
        changed = [
            RawRecord(
                source_id=key, text="", fingerprint=version, published_at=utc(1), fetched_at=now
            )
            for key, version in self.content.items()
            if known.get(f"example:{key}") != version
        ]
        return Listing(
            listed=listed | self.extra,
            changed=changed,
            warnings=["look at this"],
            unknown_ai=self.unknown_ai,
            credits=self.credits,
        )

    def to_records(self, source: Source, raw: RawRecord) -> Iterator[Record]:
        yield record(raw.source_id, fingerprint=raw.fingerprint, fetched_at=raw.fetched_at)


def test_runs_store_only_what_changed(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    sources = write(tmp_path, SOURCE.format(enabled="true"))
    adapter = FakeAdapter(a="v1", b="v1", c="v1")

    def run() -> str:
        assert main(["--all", "--local"], sources, tmp_path, {"example": adapter}) == 0
        return capsys.readouterr().out

    assert "3 results, 0 withdrawn or removed, 0 follow-ups. 3 records changed" in run()
    adapter.content = {"a": "v1", "b": "v2"}
    assert "2 results, 1 withdrawn or removed, 0 follow-ups. 2 records changed" in run()
    assert "0 records changed." in run()
    state = load_state(tmp_path / "local-data", "example")
    assert {k: (r.fingerprint, r.status) for k, r in state.items()} == {
        "example:a": ("v1", "active"),
        "example:b": ("v2", "active"),
        "example:c": ("v1", "removed"),
    }
    assert not (tmp_path / "data").exists()


def test_returning_submitters_are_kept_as_totals_only(tmp_path: Path) -> None:
    sources = write(tmp_path, SOURCE.format(enabled="true"))
    adapter = FakeAdapter(a="v1", b="v1", c="v1")
    adapter.credits = {"example:a": ("secret-one", "secret-two"), "example:b": ("secret-one",)}
    (tmp_path / "data").mkdir()
    (tmp_path / "data" / "overrides.yaml").write_text("")
    file = tmp_path / "data" / "activity" / "example.json"

    assert main(["--all"], sources, tmp_path, {"example": adapter}) == 0
    stored = json.loads(file.read_text())
    assert [(g["submitters"], g["contributions"]) for g in stored["groups"]][:2] == [(1, 1), (1, 2)]
    for path in (tmp_path / "data").rglob("*"):
        assert path.is_dir() or b"secret" not in path.read_bytes()

    # Without the accounts, as when they could not be read, the totals of the last run stay.
    adapter.credits = {}
    assert main(["--all"], sources, tmp_path, {"example": adapter}) == 0
    assert json.loads(file.read_text()) == stored


def test_excluded_records_are_not_counted_or_stored_again(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    sources = write(tmp_path, SOURCE.format(enabled="true"))
    adapter = FakeAdapter(a="v1", b="v1")
    root = tmp_path / "data"

    def run() -> str:
        assert main(["--all"], sources, tmp_path, {"example": adapter}) == 0
        return capsys.readouterr().out

    run()
    exclusion = "- action: exclude\n  records: [example:b, example:new]\n  date: 2026-01-11\n"
    (root / "overrides.yaml").write_text(exclusion)
    assert list(load_state(root, "example")) == ["example:a"]
    files = len(list(root.glob("snapshots/*/*.parquet")))
    # Edited, first listed, then gone from the source: still nothing is stored.
    for content in ({"a": "v1", "b": "v2"}, {"a": "v1", "b": "v2", "new": "v1"}, {"a": "v1"}):
        adapter.content = content
        assert "1 results, 0 withdrawn or removed, 0 follow-ups. 0 records changed." in run()
    assert len(list(root.glob("snapshots/*/*.parquet"))) == files
    # The snapshot published before the request is never edited.
    assert list(load_stored(root, "example")) == ["example:a", "example:b"]


def test_nothing_is_stored_when_records_do_not_match_the_source(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    adapter = FakeAdapter(a="v1")
    adapter.extra = {"example:lost": "v1"}
    sources = write(tmp_path, SOURCE.format(enabled="true"))
    assert main(["--all"], sources, tmp_path, {"example": adapter}) == 1
    assert "do not match" in capsys.readouterr().err
    assert load_runs(tmp_path / "data") == {}
    assert load_state(tmp_path / "data", "example") == {}


def test_the_summary_gives_each_source_before_and_after(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    sources = write(tmp_path, SOURCE.format(enabled="true"))
    adapter = FakeAdapter(a="v1", b="v1")
    summary = tmp_path / "summary.json"
    assert main(["--all", "--summary", str(summary)], sources, tmp_path, {"example": adapter}) == 0
    adapter.content = {"a": "v1"}
    assert main(["--all", "--summary", str(summary)], sources, tmp_path, {"example": adapter}) == 0
    assert json.loads(summary.read_text()) == {
        "example": {
            "name": "Example",
            "before": 2,
            "after": 1,
            "changed": 1,
            "error": None,
            "warnings": ["look at this"],
        }
    }
    adapter.extra = {"example:lost": "v1"}
    assert main(["--all", "--summary", str(summary)], sources, tmp_path, {"example": adapter}) == 1
    failed = json.loads(summary.read_text())["example"]
    assert (failed["before"], failed["after"], failed["changed"]) == (1, 1, 0)
    assert "do not match" in failed["error"]


@pytest.mark.parametrize("local", [True, False])
def test_unknown_ai_names_are_listed_by_local_runs_only(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], local: bool
) -> None:
    adapter = FakeAdapter(a="v1")
    adapter.unknown_ai = {"grace": 2, "codex (account-9)": 1}
    sources = write(tmp_path, SOURCE.format(enabled="true"))
    assert (
        main(["--all", *(["--local"] if local else [])], sources, tmp_path, {"example": adapter})
        == 0
    )
    out = capsys.readouterr()
    assert "2 declared AI names are not in ai_models.yaml" in out.err
    assert "saved in" in out.out and "ai-names-unknown" not in out.out
    listed = tmp_path / "local-data" / "ai-names-unknown" / "example.json"
    assert listed.exists() == local
    assert not (tmp_path / "data" / "ai-names-unknown").exists()
    if local:
        assert json.loads(listed.read_text()) == {"grace": 2, "codex (account-9)": 1}
