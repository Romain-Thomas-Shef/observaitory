"""The common record format: one result, or one follow-up, from one source (spec.md §5.1)."""

import re
from collections.abc import Iterable
from dataclasses import asdict, dataclass, field, replace
from datetime import UTC, datetime, timedelta
from typing import Literal

import polars as pl

_UTC = pl.Datetime("us", "UTC")

SCHEMA = pl.Schema(
    {
        "record_id": pl.String,
        "source": pl.String,
        "source_id": pl.String,
        "url": pl.String,
        "title": pl.String,
        "field": pl.String,
        "subfield": pl.String,
        "subjects": pl.List(pl.String),
        "kind": pl.String,
        "parent_id": pl.String,
        "batch_size": pl.Int64,
        "identifiers": pl.List(pl.String),
        "ai_models": pl.List(pl.String),
        "position": pl.List(pl.Float64),
        "objects": pl.List(pl.List(pl.Float64)),
        "object_names": pl.List(pl.String),
        "published_at": _UTC,
        "fetched_at": _UTC,
        "fingerprint": pl.String,
        "status": pl.String,
        "withdrawn_at": _UTC,
    }
)


@dataclass(frozen=True, kw_only=True)
class Record:
    """One record. It never holds names of people or labels given by the source."""

    record_id: str
    source: str
    source_id: str
    url: str
    title: str
    field: str
    kind: Literal["result", "follow_up"]
    published_at: datetime | None
    fetched_at: datetime
    subfield: str | None = None
    # The source's own subjects, when it gives them apart from its areas (spec.md §5.1).
    subjects: list[str] | None = None
    parent_id: str | None = None
    batch_size: int | None = None
    identifiers: list[str] = field(default_factory=list)
    ai_models: list[str] | None = None
    # ICRS right ascension and declination in degrees, of the object, and of a batch's objects.
    position: list[float] | None = None
    objects: list[list[float]] = field(default_factory=list)
    # The name of each of `objects`, None where it is not known; empty when none is.
    object_names: list[str | None] = field(default_factory=list)
    fingerprint: str | None = None
    status: Literal["active", "withdrawn", "removed"] = "active"
    withdrawn_at: datetime | None = None

    def __post_init__(self) -> None:
        for name in ("published_at", "fetched_at", "withdrawn_at"):
            value = getattr(self, name)
            if value is not None and value.utcoffset() != timedelta(0):
                raise ValueError(f"{self.record_id}: {name} must be in UTC")
        if (self.status == "active") != (self.withdrawn_at is None):
            raise ValueError(f"{self.record_id}: withdrawn_at must be set only when not active")
        if (self.kind == "follow_up") != (self.parent_id is not None):
            raise ValueError(f"{self.record_id}: only follow-ups have a parent")
        if self.object_names and len(self.object_names) != len(self.objects):
            raise ValueError(f"{self.record_id}: object_names must have one entry for each object")


# A mark that the result is withdrawn: before the title ("WITHDRAWN: …", "[Withdrawn] …") or in
# brackets after it. The word alone is not enough, as titles can be about withdrawals.
_WITHDRAWN = re.compile(
    r"^\s*(?:withdrawn\s*[:.]|withdrawn\s+[-–—]|[\[(]\s*withdrawn\s*[\])]\s*:?)\s*(?=\S)"
    r"|(?<=\S)\s*[\[(]\s*withdrawn\s*[\])]\s*$",
    re.IGNORECASE,
)


def withdrawn_by_title(record: Record, seen: datetime) -> Record:
    """The record as withdrawn since `seen`, without the mark, if its title carries one (§5.1)."""
    title = _WITHDRAWN.sub("", record.title)
    if record.status != "active" or title == record.title:
        return record
    return replace(record, title=title, status="withdrawn", withdrawn_at=seen)


def to_frame(records: Iterable[Record]) -> pl.DataFrame:
    """Return the records as a table, in a stable order."""
    rows = [asdict(record) for record in sorted(records, key=lambda r: r.record_id)]
    return pl.DataFrame(rows, schema=SCHEMA)


def from_frame(frame: pl.DataFrame) -> list[Record]:
    """Rebuild the records of a table written by `to_frame`."""
    # Snapshots written before a field was added read it as empty (spec §5.4).
    missing = [name for name in SCHEMA if name not in frame.columns]
    frame = frame.with_columns(pl.lit(None, dtype=SCHEMA[name]).alias(name) for name in missing)
    frame = frame.with_columns(pl.col("objects", "object_names").fill_null([])).select(
        SCHEMA.names()
    )
    if frame.schema != SCHEMA:
        raise ValueError("the table does not have the record columns")
    records = []
    for row in frame.iter_rows(named=True):
        for name in ("published_at", "fetched_at", "withdrawn_at"):
            if row[name] is not None:
                row[name] = row[name].astimezone(UTC)
        records.append(Record(**row))
    return records
