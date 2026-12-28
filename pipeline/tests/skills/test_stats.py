"""Counting with stats.py, compared with the pipeline's own figures."""

from datetime import date
from pathlib import Path

from pipeline import ai_models, build, store
from pipeline.tests.skills.example import run_script


def test_totals_at_the_last_full_day(cache: Path) -> None:
    code, out = run_script("stats.py", "totals", cache=cache)
    assert code == 0, out
    assert out["as_of"] == "2026-01-05"
    rows = {r["platform"]: r for r in out["platforms"]}
    assert set(rows) == {"skydex", "lefttosolve", "aixiv"}  # openaimath is disabled
    assert rows["skydex"] | {"last_run": None} == {
        "platform": "skydex",
        "name": "Skydex",
        "field": "astronomy",
        "contributions": 3,
        "follow_ups": 1,
        "change_1d": 1,
        "change_7d": 3,
        "withdrawn": 0,
        "first_contribution": "2026-01-01",
        "last_run": None,
        "records_stored": 3,
    }
    assert rows["aixiv"]["contributions"] == 1
    assert rows["aixiv"]["withdrawn"] == 1
    assert rows["lefttosolve"]["follow_ups"] == 2
    assert out["sum_of_platforms"] == 7


def test_daily_series_are_those_of_the_pages(cache: Path) -> None:
    _, out = run_script("stats.py", "daily", "--source", "lefttosolve", "aixiv", cache=cache)
    for source, days in out["days"].items():
        records = store.load_state(cache / "data", source).values()
        dates = [date.fromisoformat(d["date"]) for d in days]
        assert [d["total"] for d in days] == build.daily_totals(records, dates)
    assert out["days"]["lefttosolve"][2] == {
        "date": "2026-01-03",
        "new_results": 0,
        "new_follow_ups": 1,
        "total": 2,
    }


def test_new_on_a_day(cache: Path) -> None:
    _, out = run_script("stats.py", "new", "--date", "2026-01-05", cache=cache)
    assert out["total"] == 1
    assert out["platforms"] == {"skydex": {"results": 1, "follow_ups": 0}}
    assert out["listed"][0]["record_id"] == "skydex:ngc-2-fade"


def test_declared_ai_is_counted_as_the_pages_do(cache: Path) -> None:
    _, out = run_script("stats.py", "ai", "--top", "0", cache=cache)
    for source, ours in out["platforms"].items():
        end = date(2026, 1, 5)
        records = [
            r
            for r in store.load_state(cache / "data", source).values()
            if build._counts_on(r, end) and r.kind in build.COUNTED
        ]
        theirs = build.declared_ai(records, ai_models.default())
        if theirs is None:
            assert not ours["models"] and not ours["tools"] and not ours["other"]
            continue
        assert ours["models"] == theirs["models"]
        assert ours["tools"] == theirs["tools"]
        assert (ours["no_model_named"], ours["no_ai_stated"]) == (theirs["noModel"], theirs["noAi"])


def test_categories_and_contributors(cache: Path) -> None:
    _, out = run_script("stats.py", "categories", "--source", "skydex", cache=cache)
    # The follow-up has no category of its own and takes its parent's.
    assert out["platforms"]["skydex"] == {
        "categories": [{"name": "Binary stars", "count": 2}],
        "without_category": 1,
    }
    _, out = run_script("stats.py", "contributors", "--as-of", "2026-01-04", cache=cache)
    assert out["platforms"]["skydex"] == {"date": "2026-01-01", "submitters": 1}
    assert out["platforms"]["aixiv"] is None


def test_a_bad_day_is_an_error(cache: Path) -> None:
    code, out = run_script("stats.py", "totals", "--as-of", "2026-13-01", cache=cache)
    assert code == 1 and "YYYY-MM-DD" in out["error"]
