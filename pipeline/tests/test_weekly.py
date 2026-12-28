from datetime import UTC, date, datetime, timedelta

import pytest

from pipeline.weekly import change, draft, events_of, last_week, new_contributors

NOW = datetime(2026, 1, 19, 9, 30, tzinfo=UTC)
MONDAY = date(2026, 1, 12)
DAYS = [(date(2026, 1, 1) + timedelta(days=i)).isoformat() for i in range(18)]  # to Sunday 18


def total(per_day: list[int]) -> list[int]:
    return [sum(per_day[: i + 1]) for i in range(len(per_day))]


# 1 to 4 January, then the week of the 5th, then the week of the 12th.
OLD = [10] * 4 + [20] * 7 + [30] * 6 + [40]
YOUNG = [0] * 7 + [10] * 11  # from 8 January
SMALL = [1] * 11 + [-1] + [0] * 6


def files() -> dict:
    new = [a + b for a, b in zip(OLD, YOUNG, strict=True)]
    sources = {"old": OLD, "young": YOUNG, "small": SMALL}
    return {
        "overview.json": {
            "snapshot": "2026-01-18",
            "dates": DAYS,
            "unique": total(new),
            "uniqueNew": new,
            "sources": [
                {"key": key, "name": key.title(), "cumulative": total(values)}
                for key, values in sources.items()
            ],
        },
        **{
            f"sources/{key}.json": {
                "dates": DAYS[7:] if key == "young" else DAYS,
                "contributors": [
                    {"date": "2026-01-08", "count": 5},
                    {"date": "2026-01-14", "count": 8},
                ]
                if key == "young"
                else [],
            }
            for key in sources
        },
    }


def test_the_last_full_week() -> None:
    assert last_week(date(2026, 1, 18)) == MONDAY  # a Sunday ends its week
    assert last_week(date(2026, 1, 19)) == MONDAY
    assert last_week(date(2026, 1, 24)) == MONDAY


def test_a_draft_has_the_week_s_numbers_and_leaves_the_words() -> None:
    text = draft(files(), [], MONDAY, NOW, "@someone")
    assert "date: 2026-01-19T09:30:00Z" in text
    assert 'author: "@someone"' in text
    # 220 + 70 this week; 140 + 40 the week before; 40 + 180 + 290 in all.
    assert "[290 unique contributions](/), up 61% from the week before, for a total of 510." in text
    assert "\n\n::: figure largest-platforms until 2026-01-18\n\n" in text
    assert 'title: "Week #1 at the observAItory"' in text
    assert text.count("TO WRITE") == 3
    assert "`- [title](link), website or journal, by its authors`" in text
    assert "Worth a look" not in text and "On the observAItory" not in text
    assert text.endswith("Remove this part if none.\n")
    assert "New models" not in text
    # With no AI event, the section still asks for the week's reads.
    assert "## Reads of the week\n\nTO WRITE: what came out this week" in text
    assert "\n\n## Other reads\n\nTO WRITE: " in text


def test_an_earlier_week_and_no_author() -> None:
    text = draft(files(), [], date(2026, 1, 5), NOW, number=3)
    assert 'title: "Week #3 at the observAItory"' in text
    assert "author:" not in text
    assert "From 5 January to 11 January, the platforms gained [180 unique contributions]" in text
    assert "for a total of 220." in text


def test_contributors_first_counted_late_are_not_new() -> None:
    counts = [{"date": "2026-01-14", "count": 900}, {"date": "2026-01-16", "count": 905}]
    late = {"dates": DAYS, "contributors": counts}
    assert new_contributors([late], MONDAY) == 0
    just_started = {"dates": DAYS[13:], "contributors": counts}
    assert new_contributors([just_started], MONDAY) == 905
    assert new_contributors([files()["sources/young.json"]], MONDAY) == 3


def test_changes_are_said_in_words() -> None:
    assert change(50, 100) == ", down 50% from the week before"
    assert change(1000, 1001) == ", about the same as the week before"
    assert change(5, 0) == ""


def test_the_week_s_events() -> None:
    def event(day: int, kind: str, **more: object) -> dict:
        url = "https://example.org/"
        return {"date": date(2026, 1, day), "kind": kind, "title": f"E{day}", "url": url, **more}

    events = [
        event(18, "milestone"),
        event(12, "model", weights="closed"),
        event(11, "tool"),
        event(19, "tool"),
        event(13, "model", weights="open"),
    ]
    assert [e["title"] for e in events_of(events, MONDAY)] == ["E12", "E13", "E18"]
    text = draft(files(), events, MONDAY, NOW)
    models = "- 12 January: [E12](https://example.org/)\n- 13 January: [E13](https://example.org/)"
    assert text.endswith(f"\n\n## New models\n\n{models}\n")
    assert "## Reads of the week\n\n- 18 January: [E18](https://example.org/)\n\nTO WRITE: " in text
    assert text.index("## Other reads") < text.index("## New models")


@pytest.mark.parametrize(
    ("day", "why"),
    [
        (date(2026, 1, 13), "not a Monday"),
        (date(2026, 1, 19), "not over"),
        (date(2025, 12, 1), "no data"),
    ],
)
def test_a_week_that_cannot_be_written_is_refused(day: date, why: str) -> None:
    with pytest.raises(ValueError, match=why):
        draft(files(), [], day, NOW)
