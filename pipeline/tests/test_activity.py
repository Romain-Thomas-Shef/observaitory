from datetime import date, timedelta

from pipeline.activity import MIN_ACCOUNTS, summarise

START = date(2026, 11, 2)


def on(account: str, *days: int) -> list[tuple[str, date]]:
    return [(account, START + timedelta(days=n)) for n in days]


def crowd(*days: int) -> list[tuple[str, date]]:
    return [pair for n in range(MIN_ACCOUNTS) for pair in on(f"a{n}", *days)]


def test_a_step_counts_days_1_to_4_after_the_first() -> None:
    # The first day again is not a return; day 4 is in the first step and day 5 in the second.
    posted = crowd(0, 0) + on("four", 0, 4) + on("five", 0, 5)
    found = summarise(posted, START + timedelta(days=8))
    assert found is not None
    assert found["returns"] == [
        {"from": 1, "to": 4, "back": 1, "of": MIN_ACCOUNTS + 2},
        {"from": 5, "to": 8, "back": 1, "of": MIN_ACCOUNTS + 2},
    ]


def test_an_account_counts_only_once_its_step_is_over() -> None:
    posted = crowd(0, 3) + on("late", 1, 2)
    step = {"from": 1, "to": 4, "back": MIN_ACCOUNTS, "of": MIN_ACCOUNTS}
    found = summarise(posted, START + timedelta(days=4))
    assert found is not None and found["returns"] == [step]
    found = summarise(posted, START + timedelta(days=3))
    assert found is not None and found["returns"] == []


def test_a_step_with_too_few_accounts_is_left_out() -> None:
    posted = crowd(0)[1:]
    found = summarise(posted, START + timedelta(days=30))
    assert found is not None and found["returns"] == []


def test_steps_stop_after_56_days() -> None:
    found = summarise(crowd(0), START + timedelta(days=200))
    assert found is not None and found["returns"][-1]["to"] == 56


def test_groups_hold_every_account_and_contribution_once() -> None:
    posted = on("one", 0) + on("two", 0, 0) + on("five", *range(5)) + on("many", *[1] * 21)
    found = summarise(posted + on("one", 40), START + timedelta(days=30))
    assert found is not None
    assert [(g["submitters"], g["contributions"]) for g in found["groups"]] == [
        (1, 1),
        (2, 7),
        (0, 0),
        (1, 21),
    ]


def test_only_totals_come_out() -> None:
    found = summarise(crowd(0, 1), START + timedelta(days=7))
    assert "a1" not in str(found)
    assert summarise([], START) is None
