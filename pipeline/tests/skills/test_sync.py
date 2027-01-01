"""Downloading the data into the skill's cache, against a fake GitHub (no network)."""

from collections.abc import Mapping
from pathlib import Path

import pytest

from pipeline.tests.skills.example import build_cache, fake_github, obslib, run_script


@pytest.fixture
def remote(tmp_path: Path) -> Path:
    """A folder laid out as the repository: data/ and the two lists at the root."""
    remote = build_cache(tmp_path / "remote")
    (remote / obslib.MANIFEST).unlink()
    return remote


def test_a_first_sync_fetches_everything_and_a_second_nothing(remote: Path, tmp_path: Path) -> None:
    cache = tmp_path / "cache"
    first = obslib.sync(cache, fetch=fake_github(remote))
    assert first["downloaded_files"] == len(list((remote / "data").rglob("*.parquet"))) + 2
    assert first["sources"] == ["aixiv", "lefttosolve", "openaimath", "skydex"]
    assert (cache / "data" / "registry" / "entities.parquet").exists()
    assert (cache / "data" / "snapshots" / "2026-01-05" / "skydex.2.parquet").exists()
    assert not (cache / "data" / "contributors").exists()  # only with --extras
    assert obslib.sync(cache, fetch=fake_github(remote))["downloaded_files"] == 0
    assert obslib.sync(cache, extras=True, fetch=fake_github(remote))["downloaded_files"] == 1


def test_a_dry_run_writes_nothing(remote: Path, tmp_path: Path) -> None:
    report = obslib.sync(tmp_path / "cache", dry_run=True, fetch=fake_github(remote))
    assert report["to_download"] > 0 and report["files"]
    assert not (tmp_path / "cache").exists()


def test_a_damaged_manifest_is_made_again_without_downloads(remote: Path, tmp_path: Path) -> None:
    cache = tmp_path / "cache"
    obslib.sync(cache, fetch=fake_github(remote))
    (cache / obslib.MANIFEST).write_text("{not json", encoding="utf-8")
    with pytest.raises(obslib.ObsError, match="damaged"):
        obslib.require_cache(cache)
    assert obslib.sync(cache, fetch=fake_github(remote))["downloaded_files"] == 0
    assert obslib.require_cache(cache)["files"]


def test_a_file_that_does_not_match_its_hash_is_not_written(remote: Path, tmp_path: Path) -> None:
    honest = fake_github(remote)

    def fetch(url: str, headers: Mapping[str, str]) -> bytes:
        body = honest(url, headers)
        return body + b"!" if url.endswith(".parquet") else body

    with pytest.raises(obslib.ObsError, match="git hash"):
        obslib.sync(tmp_path / "cache", fetch=fetch)
    assert not list((tmp_path / "cache").rglob("*.parquet"))


def test_names_that_leave_the_cache_are_refused(tmp_path: Path) -> None:
    for name in ["../x", "/etc/x", "data/../../x", "data\\x", "C:/x", "data//x"]:
        with pytest.raises(obslib.ObsError, match="unsafe"):
            obslib.safe_path(tmp_path, name)
    assert obslib.safe_path(tmp_path, "data/snapshots/2026-01-02/skydex.parquet")


def test_a_token_goes_only_to_the_github_api(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GH_TOKEN", "secret")
    seen: dict[str, Mapping[str, str]] = {}

    def fetch(url: str, headers: Mapping[str, str]) -> bytes:
        seen[url] = headers
        return b"{}"

    obslib.http_get(f"{obslib.API}/x", fetch=fetch)
    obslib.http_get(f"{obslib.RAW}/x", fetch=fetch)
    assert seen[f"{obslib.API}/x"]["Authorization"] == "Bearer secret"
    assert "Authorization" not in seen[f"{obslib.RAW}/x"]
    with pytest.raises(obslib.ObsError, match="not https"):
        obslib.http_get("http://example.org/x", fetch=fetch)


def test_refs_that_could_change_the_url_are_refused() -> None:
    for ref in ["../main", "main?x=1", "-x", "a b"]:
        with pytest.raises(obslib.ObsError, match="not a branch"):
            obslib.head_commit(ref, fetch=lambda url, headers: b"")
    assert obslib.head_commit("a" * 40) == "a" * 40


def test_status_reports_the_cache_without_the_network(cache: Path) -> None:
    code, out = run_script("sync.py", "--status", cache=cache)
    assert code == 0
    assert out["sources"]["skydex"] == {
        "files": 3,
        "bytes": out["sources"]["skydex"]["bytes"],
        "first": "2026-01-02",
        "last": "2026-01-05",
    }
    assert "observAItory" in out["credit"]
