"""Store what changed in each run, and rebuild the current state from it (spec.md §5.4)."""

import json
from collections.abc import Iterable, Mapping
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import polars as pl

from pipeline.crossmatch import load_overrides
from pipeline.records import Record, from_frame, to_frame, withdrawn_by_title

State = dict[str, Record]


def _snapshot_files(root: Path, source: str) -> list[Path]:
    """Every snapshot file of a source, oldest first."""
    files = []
    for path in (root / "snapshots").glob(f"*/{source}*.parquet"):
        name, _, run = path.stem.partition(".")
        if name == source:
            files.append((date.fromisoformat(path.parent.name), int(run or 1), path))
    return [path for _, _, path in sorted(files)]


def excluded(root: Path) -> set[str]:
    """The records left out on request, by id (spec.md §11)."""
    overrides = load_overrides(root / "overrides.yaml")
    return {rid for o in overrides if o.action == "exclude" for rid in o.records}


def load_state(root: Path, source: str) -> State:
    """The records of a source as they are now, withdrawn and removed ones included, but not
    those excluded on request. Everything that shows or counts records reads them here."""
    out = excluded(root)
    return {key: r for key, r in load_stored(root, source).items() if key not in out}


def load_stored(root: Path, source: str) -> State:
    """Apply every snapshot of a source in order. Includes the records excluded on request."""
    state: State = {}
    for path in _snapshot_files(root, source):
        state.update({r.record_id: r for r in from_frame(pl.read_parquet(path))})
    return state


def known_fingerprints(state: State) -> dict[str, str | None]:
    """What we hold of the source. Removed records are left out, so one that returns is new."""
    return {key: r.fingerprint for key, r in state.items() if r.status != "removed"}


def find_changes(
    state: State,
    listed: Mapping[str, str | None],
    fetched: Iterable[Record],
    now: datetime,
) -> list[Record]:
    """Return the fetched records, plus the ones that are no longer at the source.

    A record whose title is marked as withdrawn becomes withdrawn, from the first time we see
    the mark; this includes records stored before that rule."""
    changes = []
    for record in fetched:
        before = state.get(record.record_id)
        since = before.withdrawn_at if before and before.status == "withdrawn" else None
        changes.append(withdrawn_by_title(record, since or now))
    done = {record.record_id for record in changes}
    for key in listed.keys() - done:
        if (held := state.get(key)) and (marked := withdrawn_by_title(held, now)) is not held:
            changes.append(replace(marked, fetched_at=now))
    for key in known_fingerprints(state).keys() - listed.keys():
        gone = state[key]
        changes.append(
            replace(
                gone,
                status="removed",
                fetched_at=now,
                withdrawn_at=gone.withdrawn_at or now,
            )
        )
    return changes


def write_snapshot(root: Path, source: str, changes: list[Record], now: datetime) -> Path | None:
    """Write the changes to a new file. Existing files are never touched."""
    if not changes:
        return None
    folder = root / "snapshots" / now.astimezone(UTC).date().isoformat()
    folder.mkdir(parents=True, exist_ok=True)
    run, path = 1, folder / f"{source}.parquet"
    while path.exists():
        run += 1
        path = folder / f"{source}.{run}.parquet"
    # Write aside first, so that an interrupted run cannot leave half a snapshot.
    partial = path.with_suffix(".partial")
    to_frame(changes).write_parquet(partial)
    partial.rename(path)
    return path


def load_contributors(root: Path, source: str) -> dict[date, int]:
    """Return the number of contributors at the end of each day we know of."""
    path = root / "contributors" / f"{source}.json"
    if not path.exists():
        return {}
    days = json.loads(path.read_text(encoding="utf-8"))["days"]
    return {date.fromisoformat(day): count for day, count in days.items()}


def load_authors_listed(root: Path, source: str) -> dict[date, int]:
    """Return the number of authors a source's papers name, at the end of each day counted."""
    path = root / "contributors" / f"{source}.json"
    if not path.exists():
        return {}
    days = json.loads(path.read_text(encoding="utf-8")).get("authors_listed", {})
    return {date.fromisoformat(day): count for day, count in days.items()}


def save_contributors(
    root: Path,
    source: str,
    count: int | None,
    history: Mapping[date, int],
    now: datetime,
    authors_listed: int | None = None,
) -> None:
    """Add the count for the last full day. Days already stored are not changed.

    A source may count people slightly differently from the history we work out for the past. The
    difference on the first run is kept and taken off, so the series has no jump.
    """
    if count is None:
        return
    path = root / "contributors" / f"{source}.json"
    today = now.astimezone(UTC).date()
    if path.exists():
        difference = json.loads(path.read_text(encoding="utf-8"))["difference"]
        days = load_contributors(root, source)
    else:
        difference = count - history[today] if history else 0
        days = {day: n for day, n in history.items() if day < today}
    days.setdefault(today - timedelta(days=1), count - difference)
    content = {"difference": difference, "days": {d.isoformat(): days[d] for d in sorted(days)}}
    authors = load_authors_listed(root, source)
    if authors_listed is not None:
        authors.setdefault(today - timedelta(days=1), authors_listed)
    if authors:
        content["authors_listed"] = {d.isoformat(): authors[d] for d in sorted(authors)}
    text = json.dumps(content, indent=2)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text + "\n", encoding="utf-8")


def save_activity(root: Path, source: str, totals: Mapping[str, object], now: datetime) -> None:
    """Replace how often a source's submitters return (spec.md §7.2). Each run works out the
    whole past again, so only the latest is kept."""
    path = root / "activity" / f"{source}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps({"fetched_at": now.isoformat()} | dict(totals), indent=2)
    path.write_text(text + "\n", encoding="utf-8")


def load_runs(root: Path) -> dict[str, datetime]:
    """Return the time of the last successful run of each source."""
    path = root / "runs.json"
    if not path.exists():
        return {}
    runs = json.loads(path.read_text(encoding="utf-8"))
    return {source: datetime.fromisoformat(time) for source, time in runs.items()}


def save_run(root: Path, source: str, now: datetime) -> None:
    """Note that a source was read successfully, even if nothing had changed."""
    runs = load_runs(root) | {source: now}
    text = json.dumps({k: runs[k].isoformat() for k in sorted(runs)}, indent=2)
    root.mkdir(parents=True, exist_ok=True)
    (root / "runs.json").write_text(text + "\n", encoding="utf-8")
