from pathlib import Path

from pipeline.config import load_sources
from pipeline.review import pairs
from pipeline.store import save_run, write_snapshot
from pipeline.tests.factory import record, utc

SOURCES = """
aixiv:
  name: aiXiv
  adapter: aixiv
  field: mathematics
  homepage: https://example.org
  enabled: true
palomar:
  name: Palomar
  adapter: palomar
  field: mathematics
  homepage: https://example.org
  enabled: true
"""

TITLES = {
    "aixiv": "Strict Dirichlet Pólya inequality on simply connected planar domains",
    "palomar": "Strict Dirichlet Pólya Inequality for Simply Connected Planar Domains",
}


def stored(root: Path) -> dict:
    (root / "sources.yaml").write_text(SOURCES)
    for key, title in TITLES.items():
        found = record("1", record_id=f"{key}:1", source=key, title=title, published_at=utc(2))
        write_snapshot(root, key, [found], utc(5))
        save_run(root, key, utc(5))
    return load_sources(root / "sources.yaml")


def test_proposals_come_with_what_a_person_needs_to_decide(tmp_path: Path) -> None:
    rows = pairs(tmp_path, stored(tmp_path))
    assert len(rows) == 1
    assert rows[0]["score"] >= 90
    assert rows[0]["a"] == {
        "id": "aixiv:1",
        "platform": "aiXiv",
        "title": TITLES["aixiv"],
        "url": "https://example.org/1",
        "date": "2026-01-02",
    }
    assert rows[0]["b"]["platform"] == "Palomar"


def test_a_decided_pair_is_no_longer_proposed(tmp_path: Path) -> None:
    sources = stored(tmp_path)
    (tmp_path / "overrides.yaml").write_text(
        "- action: split\n  records: [aixiv:1, palomar:1]\n  reason: reviewed\n"
    )
    assert pairs(tmp_path, sources) == []


def test_no_records_no_proposals(tmp_path: Path) -> None:
    assert pairs(tmp_path, {}) == []
