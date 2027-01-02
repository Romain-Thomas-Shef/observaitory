"""Turn the stored records into the small JSON files the site is built from (spec.md §7)."""

import random
from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

from pipeline import ai_models, crossmatch
from pipeline.config import Source
from pipeline.records import Record
from pipeline.store import load_authors_listed, load_contributors, load_runs, load_state

FIELD_NAMES = {
    "mathematics": "Mathematics",
    "theoretical_cs": "Theoretical computer science",
    "astronomy": "Astronomy",
    "earth_science": "Earth science",
    "history": "History",
    "physics": "Physics",
    "computer_science": "Computer science",
    "biology": "Biology",
    "statistics": "Statistics",
    "economics": "Economics",
    "electrical_engineering": "Electrical engineering",
    "finance": "Finance",
    "medicine": "Medicine",
    "chemistry": "Chemistry",
    "materials_science": "Materials science",
    "archaeology": "Archaeology",
    "neuroscience": "Neuroscience",
    "many": "Many fields",
}


def _day(time: datetime) -> date:
    return time.astimezone(UTC).date()


COUNTED = ("result", "follow_up")


def daily_totals(records: Iterable[Record], days: list[date]) -> list[int]:
    """Return the number of contributions at the end of each day (spec §5.1).

    Results and follow-ups both count, from their publication until they are withdrawn or removed.
    """
    change: Counter[date] = Counter()
    for record in records:
        if record.kind not in COUNTED:
            continue
        change[_published(record)] += 1
        if record.withdrawn_at:
            change[_day(record.withdrawn_at)] -= 1
    total = sum(n for day, n in change.items() if day < days[0])
    totals = []
    for day in days:
        total += change[day]
        totals.append(total)
    return totals


def _unique_works(
    records: Iterable[Record], entities: Iterable[crossmatch.Entity]
) -> list[list[Record]]:
    """Return the contributions of all sources, with the listings of one work together (§7)."""
    work_of = {
        rid: entity.key for entity in entities if entity.kind == "work" for rid in entity.record_ids
    }
    groups: dict[str, list[Record]] = defaultdict(list)
    for record in records:
        if record.kind in COUNTED:
            groups[work_of.get(record.record_id, record.record_id)].append(record)
    return list(groups.values())


def unique_new(
    records: Iterable[Record], entities: Iterable[crossmatch.Entity], days: list[date]
) -> list[int]:
    """Return how many unique contributions first appeared on each day, those withdrawn since
    included (§7)."""
    new = Counter(min(map(_published, members)) for members in _unique_works(records, entities))
    return [new[day] for day in days]


def unique_totals(
    records: Iterable[Record], entities: Iterable[crossmatch.Entity], days: list[date]
) -> list[int]:
    """Return the number of unique contributions across all sources at the end of each day (§7).

    A work listed on several sources counts once, from the day it first appeared on any of them,
    until every listing of it is withdrawn or removed."""
    change: Counter[date] = Counter()
    for members in _unique_works(records, entities):
        change[min(map(_published, members))] += 1
        if all(r.withdrawn_at for r in members):
            change[max(_day(r.withdrawn_at) for r in members if r.withdrawn_at)] -= 1
    total = sum(n for day, n in change.items() if day < days[0])
    totals = []
    for day in days:
        total += change[day]
        totals.append(total)
    return totals


def last_full_day(runs: Iterable[datetime]) -> date:
    """Return the last day every run covers. The day of a run is still in progress."""
    return min(map(_day, runs)) - timedelta(days=1)


def behind(runs: Mapping[str, datetime]) -> list[str]:
    """Return the sources last read the longest ago, if others were read on a later day. They
    are what keeps `last_full_day` back (spec §7)."""
    first, last = min(map(_day, runs.values())), max(map(_day, runs.values()))
    return [key for key, run in runs.items() if _day(run) == first] if first < last else []


def _published(record: Record) -> date:
    return _day(record.published_at or record.fetched_at)


def _counts_on(record: Record, day: date) -> bool:
    ended = record.withdrawn_at and _day(record.withdrawn_at) <= day
    return _published(record) <= day and not ended


def _days(start: date, end: date) -> list[date]:
    return [start + timedelta(days=n) for n in range((end - start).days + 1)]


def contributors_on(counts: Mapping[date, int], end: date) -> int | None:
    """Return the number of contributors at the end of `end`, or None if not counted by then."""
    known = [day for day in counts if day <= end]
    return counts[max(known)] if known else None


def overview(
    sources: Mapping[str, Source],
    states: Mapping[str, list[Record]],
    end: date,
    contributors: Mapping[str, Mapping[date, int]] | None = None,
    fetched_at: datetime | None = None,
    entities: Iterable[crossmatch.Entity] = (),
) -> dict[str, Any] | None:
    """Return the data of the front page, or None if nothing was published by `end`.

    `fetched_at` is the latest run of any source, shown as the data's freshness. `entities` are
    the works and problems found on two or more sources, so that `unique` counts a work once."""
    entities = list(entities)
    everything = [r for records in states.values() for r in records]
    published = [_published(r) for rs in states.values() for r in rs if r.kind in COUNTED]
    if not published or min(published) > end:
        return None
    days = _days(min(published), end)
    return {
        "snapshot": end.isoformat(),
        **({"fetchedAt": fetched_at.isoformat()} if fetched_at else {}),
        "dates": [day.isoformat() for day in days],
        "sources": [
            {
                "key": key,
                "name": sources[key].name,
                "field": FIELD_NAMES[sources[key].field],
                "cumulative": daily_totals(records, days),
            }
            | (
                {"contributors": n}
                if (n := contributors_on((contributors or {}).get(key, {}), end)) is not None
                else {}
            )
            # Its contributors are only those of the papers published there.
            | ({"imports": True} if sources[key].imports else {})
            for key, records in states.items()
        ],
        "unique": unique_totals(everything, entities, days),
        "uniqueNew": unique_new(everything, entities, days),
    }


def across_sources(
    key: str, sources: Mapping[str, Source], entities: Iterable[crossmatch.Entity]
) -> dict[str, Any]:
    """How one source's results meet other sources: copies of works, and shared problems."""
    copies: Counter[str] = Counter()
    problems = 0
    for entity in entities:
        own = [rid for rid in entity.record_ids if rid.split(":", 1)[0] == key]
        if not own:
            continue
        if entity.kind == "work":
            for other in {rid.split(":", 1)[0] for rid in entity.record_ids} - {key}:
                copies[sources[other].name] += len(own)
        else:
            problems += 1
    return {
        "copies": [{"source": name, "count": n} for name, n in copies.most_common()],
        "sharedProblems": problems,
    }


def own_and_imported(
    source: Source, counted: Iterable[Record], authors: Mapping[date, int], end: date
) -> dict[str, Any] | None:
    """How many contributions were published at the source and how many it took from elsewhere,
    for a source that does both. An import is stored with a link to its original."""
    if not source.imports:
        return None
    imported = [any(i.startswith("original: ") for i in r.identifiers) for r in counted]
    listed = contributors_on(authors, end)
    return {
        "own": imported.count(False),
        "imported": imported.count(True),
        "explained": source.imports,
        **({"authors": listed} if listed is not None else {}),
    }


SAMPLE = 50  # contributions drawn at random for a source's page, which shows a few of them


def source_page(
    source: Source,
    records: list[Record],
    contributors: Mapping[date, int],
    end: date,
    run: datetime,
    across: Mapping[str, Any] | None = None,
    catalogue: ai_models.Catalogue | None = None,
    authors_listed: Mapping[date, int] | None = None,
) -> dict[str, Any] | None:
    """Return the data of one source's page, or None if nothing was published by `end`."""
    published = [_published(r) for r in records if r.kind in COUNTED]
    if not published or min(published) > end:
        return None
    days = _days(min(published), end)
    new = {
        kind: Counter(_published(r) for r in records if r.kind == kind)
        for kind in ("result", "follow_up")
    }
    results = [r for r in records if r.kind == "result" and _counts_on(r, end)]
    follow_ups = [r for r in records if r.kind == "follow_up" and _counts_on(r, end)]
    per_result = Counter(r.parent_id for r in follow_ups)
    # A follow-up is about what it follows up, so it takes that area when it has none.
    by_id = {r.record_id: r for r in records}

    def area(r: Record) -> str | None:
        parent = by_id.get(r.parent_id) if r.parent_id else None
        return r.subfield or (parent.subfield if parent else None)

    # Drawn again each day, and the same for every build of a day.
    draw = random.Random(f"{source.key} {end}")
    sample = draw.sample(sorted(results, key=lambda r: r.record_id), min(SAMPLE, len(results)))
    return {
        "key": source.key,
        "name": source.name,
        "field": FIELD_NAMES[source.field],
        "homepage": source.homepage,
        "about": source.about,
        "counting": source.counting,
        "licence": source.licence,
        "areas": source.areas,
        "snapshot": end.isoformat(),
        "fetchedAt": run.isoformat(),
        "dates": [day.isoformat() for day in days],
        "cumulative": daily_totals(records, days),
        # Everything published on a day, even if withdrawn since, so past days never change.
        "newResults": [new["result"][day] for day in days],
        "newFollowUps": [new["follow_up"][day] for day in days],
        # Withdrawn by their authors or removed from the source.
        "withdrawn": sum(day <= end for day in published) - len(results) - len(follow_ups),
        "followUps": len(follow_ups),
        # Whether they are the steps of a proof, and called so.
        "steps": source.steps,
        "contributors": [
            {"date": day.isoformat(), "count": contributors[day]}
            for day in sorted(contributors)
            if day <= end
        ],
        # Contributions still without a category get a bar of their own, so the figure adds up.
        "withoutCategory": sum(not area(r) for r in results + follow_ups),
        "subfields": [
            {"name": name, "count": count}
            for name, count in Counter(
                area(r) for r in results + follow_ups if area(r)
            ).most_common()
        ],
        **(
            {"imports": imports}
            if (
                imports := own_and_imported(source, results + follow_ups, authors_listed or {}, end)
            )
            else {}
        ),
        **({"acrossSources": dict(across)} if across else {}),
        **(
            {"declaredAi": ai | {"where": source.ai}}
            if catalogue and (ai := declared_ai(results + follow_ups, catalogue))
            else {}
        ),
        "sample": [
            {
                "title": r.title,
                "url": r.url,
                "date": _published(r).isoformat(),
                "followUps": per_result[r.record_id],
            }
            for r in sample
        ],
    }


def declared_ai(records: Iterable[Record], catalogue: ai_models.Catalogue) -> dict[str, Any] | None:
    """Contributions by the models and tools they name (spec §7.1), or None if none names any.

    A contribution naming two counts for each. One naming an AI the list does not know counts as
    "Other" among the models. Of those naming no model (or tool), some still say AI was used
    (`noModel`, `noTool`) and the rest mention no AI at all (`noAi`)."""
    models: Counter[tuple[str, str]] = Counter()
    tools: Counter[tuple[str, str]] = Counter()
    no_model = no_tool = no_ai = other = total = stated = 0
    for record in records:
        total += 1
        found = ai_models.classify(catalogue, record.ai_models or [])
        stated += bool(found.names) or found.unknown
        kinds = {n.kind for n in found.names}
        models.update((n.name, n.company) for n in found.names if n.kind == "model")
        tools.update((n.name, n.company) for n in found.names if n.kind == "tool")
        other += found.unknown
        mentioned = (
            bool(found.names) or found.unknown or ai_models.NOT_NAMED in (record.ai_models or [])
        )
        no_ai += not mentioned
        no_model += mentioned and "model" not in kinds and not found.unknown
        no_tool += mentioned and "tool" not in kinds
    if not models and not tools and not other:
        return None

    def bars(counts: Counter[tuple[str, str]]) -> list[dict[str, Any]]:
        return [
            {"name": name, "company": company, "count": count}
            for (name, company), count in sorted(counts.items(), key=lambda i: (-i[1], i[0]))
        ]

    return {
        "total": total,
        "stated": stated,
        "models": bars(models),
        "tools": bars(tools),
        "other": other,
        "noModel": no_model,
        "noTool": no_tool,
        "noAi": no_ai,
    }


def page_files(
    root: Path,
    sources: Mapping[str, Source],
    runs: Mapping[str, datetime],
    records: Iterable[Record],
    entities: list[crossmatch.Entity],
    end: date,
    kind: str,
) -> dict[str, Any]:
    """The data of the front page (`overview.json`) and of each source's page
    (`sources/<source>.json`), from the stored records; `kind` is official or local data.

    Written before every site build (pipeline/search.py), so it always fits the code."""
    states: dict[str, list[Record]] = {key: [] for key in sources if key in runs}
    for record in records:
        states[record.source].append(record)
    contributors = {key: load_contributors(root, key) for key in states}
    files: dict[str, Any] = {}
    if data := overview(sources, states, end, contributors, max(runs.values()), entities):
        files["overview.json"] = {"data": kind} | data
        if late := behind(runs):
            files["overview.json"]["behind"] = {
                "sources": [sources[key].name for key in late],
                "lastRead": _day(runs[late[0]]).isoformat(),
            }
    for key, held in states.items():
        across = across_sources(key, sources, entities)
        page = source_page(
            sources[key],
            held,
            contributors[key],
            end,
            runs[key],
            across,
            ai_models.default(),
            load_authors_listed(root, key),
        )
        if page:
            files[f"sources/{key}.json"] = page
    return files


def build(root: Path, sources: Mapping[str, Source]) -> None:
    """Write the registry of works and problems from everything stored under `root`.

    A disabled source is left out; its snapshots stay (spec.md §4)."""
    runs = {key: run for key, run in load_runs(root).items() if key in sources}
    runs = {key: run for key, run in runs.items() if sources[key].enabled}
    if not runs:
        return
    end = last_full_day(runs.values())
    # Works and problems found on two or more sources (spec §6), up to the last full day.
    overrides = crossmatch.load_overrides(root / "overrides.yaml")
    records = [r for key in sources if key in runs for r in load_state(root, key).values()]
    counted = [r for r in records if _published(r) <= end]
    entities = crossmatch.match(counted, overrides)
    registry = root / "registry" / "entities.parquet"
    registry.parent.mkdir(parents=True, exist_ok=True)
    crossmatch.to_frame(entities).write_parquet(registry)
    # Close titles, for a person to accept or reject in overrides.yaml (spec §6.2).
    crossmatch.proposals(counted, entities, overrides).write_parquet(
        registry.parent / "proposals.parquet"
    )
