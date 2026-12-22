"""How often submitters return, and how contributions are spread among them (spec.md §7.2).

Accounts are only used to tell submitters apart while this runs: what it returns is totals.
"""

from collections import defaultdict
from collections.abc import Iterable
from datetime import date
from typing import Any

# Days after an account's first one, in steps: 1 to 4, 5 to 8, and so on.
STEP = 4
DAYS = 56
# A rate from fewer accounts would jump with each person.
MIN_ACCOUNTS = 50
# Contributions so far, from and to; the last group has no end.
GROUPS: tuple[tuple[int, int | None], ...] = ((1, 1), (2, 5), (6, 20), (21, None))


def summarise(posted: Iterable[tuple[str, date]], until: date) -> dict[str, Any] | None:
    """Return the totals for the contributions up to `until`, given as (account, day), or None
    if there are none."""
    days: dict[str, list[date]] = defaultdict(list)
    for account, day in posted:
        if day <= until:
            days[account].append(day)
    if not days:
        return None
    accounts = list(days.values())
    return {
        "until": until.isoformat(),
        "returns": _returns(accounts, until),
        "groups": _groups(accounts),
    }


def _returns(accounts: list[list[date]], until: date) -> list[dict[str, int]]:
    """For each step of days after the first one: how many accounts have had all of it, and how
    many of those posted in it. Stops at the first step with too few accounts."""
    returns: list[dict[str, int]] = []
    for end in range(STEP, DAYS + 1, STEP):
        start = end - STEP + 1
        measured = [days for days in accounts if (until - min(days)).days >= end]
        if len(measured) < MIN_ACCOUNTS:
            break
        back = sum(any(start <= (day - min(days)).days <= end for day in days) for days in measured)
        returns.append({"from": start, "to": end, "back": back, "of": len(measured)})
    return returns


def _groups(accounts: list[list[date]]) -> list[dict[str, int | None]]:
    counts = [len(days) for days in accounts]
    groups: list[dict[str, int | None]] = []
    for start, end in GROUPS:
        inside = [n for n in counts if n >= start and (end is None or n <= end)]
        groups.append(
            {"from": start, "to": end, "submitters": len(inside), "contributions": sum(inside)}
        )
    return groups
