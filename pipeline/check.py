"""Check the snapshots before they are merged (spec.md §5.4). CI runs it; it changes nothing."""

import re
import sys
from collections.abc import Sequence
from datetime import date
from pathlib import Path

import polars as pl

from pipeline.records import SCHEMA, from_frame

# Fields that are never empty (spec.md §5.1). `objects` and `object_names` may be absent from
# older snapshots.
_REQUIRED = (
    "record_id",
    "source",
    "source_id",
    "url",
    "title",
    "field",
    "kind",
    "identifiers",
    "objects",
    "object_names",
    "fetched_at",
    "status",
)
_VALUES = {"kind": ("result", "follow_up"), "status": ("active", "withdrawn", "removed")}
# Columns added after the first snapshots. Add a new field of the record here too.
_ADDED = {"position", "objects", "object_names", "subjects"}
# `skydex.parquet`, then `skydex.2.parquet` for a second run on the same day.
_NAME = re.compile(r"([^.]+)(?:\.([2-9]|[1-9]\d+))?\.parquet")


def _place(path: Path) -> tuple[date, str, int] | None:
    """The day, source and run a snapshot's path stands for, or None if it is misnamed."""
    name = _NAME.fullmatch(path.name)
    try:
        day = date.fromisoformat(path.parent.name)
    except ValueError:
        return None
    if name is None or day.isoformat() != path.parent.name:
        return None
    return day, name[1], int(name[2] or 1)


def _check_rows(frame: pl.DataFrame, source: str) -> list[str]:
    """What is wrong with the records of a table that has the right columns."""
    if frame.is_empty():
        return ["it holds no records"]
    problems = []
    for name in _REQUIRED:
        if name in frame.columns and (empty := frame[name].null_count()):
            problems.append(f"`{name}` is empty in {empty:,} records")
    for name, allowed in _VALUES.items():
        if other := sorted(set(frame[name].drop_nulls()) - set(allowed)):
            problems.append(f"`{name}` has unknown values: {', '.join(other)}")
    if set(frame["source"].drop_nulls()) - {source}:
        problems.append("`source` is not the one in the file's name")
    expected = pl.lit(f"{source}:") + pl.col("source_id")
    if wrong := frame.filter(pl.col("record_id") != expected).height:
        problems.append(f"`record_id` is not `<source>:<source_id>` in {wrong:,} records")
    if twice := frame.height - frame["record_id"].n_unique():
        problems.append(f"{twice:,} records are there more than once")
    if problems:
        return problems
    try:
        from_frame(frame)  # applies the rules between fields
    except ValueError as error:
        return [str(error)]
    return []


def check_snapshots(root: Path) -> list[str]:
    """Return what is wrong with the snapshots under `root`, one line each."""
    problems = []
    placed = []
    folder = root / "snapshots"
    for path in sorted(p for p in folder.rglob("*") if p.is_file() and p.name[0] != "."):
        place = _place(path) if path.parent.parent == folder else None
        if place is None:
            problems.append(f"{path}: not named snapshots/<YYYY-MM-DD>/<source>[.<run>].parquet")
        else:
            placed.append((place, path))

    # A snapshot may lack a column only if it was written before the column was added: none from
    # an earlier day, and no earlier one of the same source, has it.
    before: set[str] = set()
    today: dict[str, set[str]] = {}
    current = None
    for (day, source, _), path in sorted(placed):
        if day != current:
            before = before.union(*today.values())
            today, current = {}, day
        try:
            frame = pl.read_parquet(path)
        except (pl.exceptions.PolarsError, OSError) as error:
            problems.append(f"{path}: cannot be read ({error})")
            continue
        columns = set(frame.columns)
        found = [f"unknown column `{name}`" for name in sorted(columns - set(SCHEMA))]
        added_later = _ADDED - before - today.get(source, set())
        found += [f"column `{n}` is missing" for n in SCHEMA if n not in columns | added_later]
        found += [
            f"column `{name}` is {frame.schema[name]}, not {SCHEMA[name]}"
            for name in SCHEMA
            if name in columns and frame.schema[name] != SCHEMA[name]
        ]
        today.setdefault(source, set()).update(columns & set(SCHEMA))
        problems += [f"{path}: {problem}" for problem in found or _check_rows(frame, source)]
    return problems


def main(argv: Sequence[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    root = Path(args[0]) if args else Path("data")
    problems = check_snapshots(root)
    for problem in problems:
        print(f"::error::{problem}")
    if not problems:
        print(f"{len(list((root / 'snapshots').glob('*/*.parquet')))} snapshots are in order.")
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
