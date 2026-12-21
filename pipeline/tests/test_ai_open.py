"""The file of "Open-weight models" (spec.md §8.4)."""

from datetime import date
from pathlib import Path

from pipeline import ai_models
from pipeline.ai_open import files
from pipeline.tests.factory import utc
from pipeline.tests.test_search import at, sources

CATALOGUE = """
models:
  Open Lab:
    Open One: {match: 'open[-\\s]?one', weights: 'https://example.org/open-one', licence: MIT}
    Open, version not stated: {match: 'openlab', generic: family, weights: 'https://example.org/lab'}
    Unused Open: {match: 'unused', weights: 'https://example.org/unused', licence: Apache 2.0}
  Closed Lab:
    Closed One: {match: 'closed[-\\s]?one'}
tools:
  Closed Lab:
    Closed Tool: {match: 'closed[-\\s]?tool'}
"""


def many(source: str, prefix: str, n: int, models: list[str], day: int) -> list:
    return [at(source, f"{prefix}{i}", ai_models=models, published_at=utc(day)) for i in range(n)]


def test_open_weights(tmp_path: Path) -> None:
    (tmp_path / "ai_models.yaml").write_text(CATALOGUE)
    catalogue = ai_models.load(tmp_path / "ai_models.yaml")
    records = [
        # Week of 5 January: 25 contributions name a model.
        *many("example", "c", 15, ["Closed One"], 6),
        *many("example", "o", 4, ["Open One"], 6),
        # A tool is not a model: open alone.
        *many("example", "t", 2, ["Open One", "Closed Tool"], 6),
        *many("other", "m", 3, ["Open One", "Closed One"], 7),
        at("other", "v", ai_models=["openlab"], published_at=utc(7)),
        at("example", "silent", published_at=utc(7)),
        at(
            "example",
            "gone",
            ai_models=["Open One"],
            published_at=utc(7),
            status="withdrawn",
            withdrawn_at=utc(8),
        ),
        # Week of 12 January: too few for a share, still counted.
        *many("example", "d", 2, ["Open One"], 13),
        # After the last full day: left out.
        *many("other", "late", 30, ["Open One"], 25),
    ]
    out = files(sources(tmp_path), records, date(2026, 1, 20), catalogue)["open.json"]
    assert out["weeks"] == ["2026-01-05", "2026-01-12", "2026-01-19"]
    assert out["all"] == [[25, 7, 3], [2, 2, 0], [0, 0, 0]]
    assert [(s["key"], s["counts"]) for s in out["sources"]] == [
        ("example", [23, 8, 0]),
        ("other", [4, 1, 3]),
    ]
    # Every open model of the list, the most named first, with its page and licence.
    assert [(m["name"], m["contributions"]) for m in out["models"]] == [
        ("Open One", 11),
        ("Open, version not stated", 1),
        ("Unused Open", 0),
    ]
    assert out["models"][0]["weights"] == "https://example.org/open-one"
    assert out["models"][0]["licence"] == "MIT"
    assert out["models"][1]["licence"] is None


def test_no_week_with_enough(tmp_path: Path) -> None:
    out = files(sources(tmp_path), [], date(2026, 1, 20), ai_models.default())["open.json"]
    assert out == {"until": "2026-01-20", "weeks": [], "all": []}
