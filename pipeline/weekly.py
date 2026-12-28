"""Write the draft of the weekly Control Room note (spec.md §8.5).

The numbers come from the stored records; the words are left to the maintainer, as lines starting
with `TO WRITE`. The site's tests fail while a note has one, so a draft cannot be merged."""

import argparse
import sys
from collections.abc import Mapping, Sequence
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

import yaml

from pipeline import crossmatch
from pipeline.build import _published, last_full_day, page_files
from pipeline.config import SOURCES_FILE, Source, load_sources
from pipeline.store import load_runs, load_state

REPOSITORY = Path(__file__).resolve().parent.parent
NOTES = REPOSITORY / "site" / "src" / "control-room"
TO_WRITE = "TO WRITE"
WEEK = timedelta(days=7)


def pages(root: Path, sources: Mapping[str, Source], kind: str) -> dict[str, Any]:
    """The data of the site's pages, as the site build makes it; empty with no records."""
    sources = {key: source for key, source in sources.items() if source.enabled}
    runs = {key: run for key, run in load_runs(root).items() if key in sources}
    if not runs:
        return {}
    end = last_full_day(runs.values())
    records = [r for key in runs for r in load_state(root, key).values()]
    overrides = crossmatch.load_overrides(root / "overrides.yaml")
    entities = crossmatch.match([r for r in records if _published(r) <= end], overrides)
    return page_files(root, sources, runs, records, entities, end, kind)


def last_week(end: date) -> date:
    """The Monday of the last week that is over on `end`, the last full day of data."""
    return end - timedelta(days=(end.weekday() + 1) % 7 + 6)


def _long(day: date) -> str:
    return f"{day.day} {day:%B}"


def _at(dates: Sequence[str], values: Sequence[int], day: date) -> int:
    """A running total at the end of `day`; 0 before it starts."""
    held = [value for at, value in zip(dates, values, strict=True) if at <= day.isoformat()]
    return held[-1] if held else 0


def change(now: int, before: int) -> str:
    """How a week compares with the one before."""
    if before <= 0:
        return ""
    percent = round(100 * (now - before) / before)
    if percent == 0:
        return ", about the same as the week before"
    return f", {'up' if percent > 0 else 'down'} {abs(percent)}% from the week before"


def new_contributors(source_pages: Sequence[Mapping[str, Any]], monday: date) -> int:
    """New contributors in the week from `monday`, added over platforms.

    A platform whose contributors were first counted during the week, long after it started,
    is left out: all those it already had would look new."""
    eve, total = monday - timedelta(days=1), 0
    for page in source_pages:
        counts = [c for c in page.get("contributors") or [] if c["count"] is not None]
        if not counts:
            continue
        if counts[0]["date"] > eve.isoformat() >= page["dates"][0]:
            continue
        dates, values = [c["date"] for c in counts], [c["count"] for c in counts]
        total += _at(dates, values, monday + timedelta(days=6)) - _at(dates, values, eve)
    return total


def events_of(events: Sequence[Mapping[str, Any]], monday: date) -> list[Mapping[str, Any]]:
    """The week's AI events (spec.md §5.5), open-weight models included."""
    return sorted(
        (e for e in events if monday <= e["date"] < monday + WEEK),
        key=lambda e: e["date"],
    )


def _event(event: Mapping[str, Any]) -> str:
    return f"- {_long(event['date'])}: [{event['title']}]({event['url']})"


def draft(
    files: Mapping[str, Any],
    events: Sequence[Mapping[str, Any]],
    monday: date,
    now: datetime,
    author: str | None = None,
    number: int = 1,
) -> str:
    """The note's text for the week from `monday`, the `number`th weekly note."""
    data = files["overview.json"]
    if monday.weekday() != 0:
        raise ValueError(f"{monday} is not a Monday")
    sunday = monday + timedelta(days=6)
    if sunday.isoformat() > data["snapshot"]:
        raise ValueError(f"the week of {monday} is not over in the data ({data['snapshot']})")
    if sunday.isoformat() < data["dates"][0]:
        raise ValueError(f"there is no data for the week of {monday}")

    def week(values: Sequence[int], start: date) -> int:
        last = start + timedelta(days=6)
        return _at(data["dates"], values, last) - _at(
            data["dates"], values, start - timedelta(days=1)
        )

    unique = week(data["unique"], monday)
    unique_before = week(data["unique"], monday - WEEK)
    total = _at(data["dates"], data["unique"], sunday)
    source_pages = {
        s["key"]: files[f"sources/{s['key']}.json"]
        for s in data["sources"]
        if f"sources/{s['key']}.json" in files
    }
    people = new_contributors(list(source_pages.values()), monday)
    people_before = new_contributors(list(source_pages.values()), monday - WEEK)

    news = events_of(events, monday)
    models = [_event(e) for e in news if e["kind"] == "model"]
    others = [_event(e) for e in news if e["kind"] != "model"]
    lines = [
        "---",
        f'title: "Week #{number} at the observAItory"',
        f"date: {now.astimezone(UTC):%Y-%m-%dT%H:%M:%SZ}",
        *([f'author: "{author}"'] if author else []),
        "---",
        "",
        f"{TO_WRITE}: two or three sentences on what stood out this week, and why it matters.",
        "",
        "## Worth a look",
        "",
        f"{TO_WRITE}: one to three contributions or problems, each with a link and why you "
        "chose it. No authors' names.",
        "",
        "## The week in numbers",
        "",
        f"From {_long(monday)} to {_long(sunday)}, the platforms gained "
        f"[{unique:,} unique contributions](/){change(unique, unique_before)}, "
        f"for a total of {total:,}. They also gained "
        f"[{people:,} contributors](/observations/submitters/){change(people, people_before)}, "
        "counting someone once on each platform.",
        "",
        f"::: figure largest-platforms until {sunday}",
        "",
    ]
    lines += ["## Reads of the week", ""]
    if others:
        lines += [*others, ""]
    lines += [
        f"{TO_WRITE}: what came out this week on AI and science, one per line, with no summary: "
        f"`- [title](link), by its authors`. Remove this {'line' if others else 'part'} if none.",
        "",
        "## Other reads",
        "",
        f"{TO_WRITE}: what is worth reading but came out before this week, in the same form. "
        "Remove this part if none.",
        "",
    ]
    if models:
        lines += ["## New models", "", *models, ""]
    lines += [
        "## On the observAItory",
        "",
        f"{TO_WRITE}: new pages, platforms or fixes, in a line or two. Remove this part if none.",
    ]
    return "\n".join(lines) + "\n"


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="pipeline.weekly", description=__doc__)
    parser.add_argument(
        "--week", type=date.fromisoformat, help="its Monday; default: the last full week"
    )
    parser.add_argument("--author", help='name to show under the date, such as "@handle"')
    parser.add_argument("--data", choices=["official", "local"], default="official")
    parser.add_argument("--out", type=Path, default=NOTES, help="folder to write to")
    args = parser.parse_args(argv)
    root = REPOSITORY / ("local-data" if args.data == "local" else "data")
    files = pages(root, load_sources(SOURCES_FILE), args.data)
    if "overview.json" not in files:
        print(f"No records under {root}.", file=sys.stderr)
        return 1
    data = files["overview.json"]
    monday = args.week or last_week(date.fromisoformat(data["snapshot"]))
    now = datetime.now(UTC)
    path = args.out / f"{now:%Y-%m-%d}-week-of-{monday.day}-{monday:%B}.md".lower()
    written = sorted(args.out.glob(f"*-week-of-{monday.day}-{monday:%B}.md".lower()))
    if any(p.name[:4] == f"{now:%Y}" for p in written):
        print(f"There is already a note for that week: {written[-1]}", file=sys.stderr)
        return 1
    events = yaml.safe_load((REPOSITORY / "data" / "events.yaml").read_text(encoding="utf-8")) or []
    try:
        number = len(list(args.out.glob("*-week-of-*.md"))) + 1
        text = draft(files, events, monday, now, args.author, number)
    except ValueError as error:
        print(f"No draft: {error}.", file=sys.stderr)
        return 1
    path.write_text(text, encoding="utf-8")
    if late := data.get("behind"):
        names = ", ".join(late["sources"])
        print(f"Careful: {names} last read on {late['lastRead']}; its week may be incomplete.")
    print(f"Draft written to {path}. Replace its {text.count(TO_WRITE)} {TO_WRITE} lines.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
