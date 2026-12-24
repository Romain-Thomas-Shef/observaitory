"""What every source adapter provides. See the adapter contract in CLAUDE.md."""

from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Protocol

import httpx

from pipeline.config import Source
from pipeline.records import Record


@dataclass(frozen=True, kw_only=True)
class RawRecord:
    """The content of one new or changed record, as the source gives it."""

    source_id: str
    text: str
    fingerprint: str
    published_at: datetime
    fetched_at: datetime
    withdrawn_at: datetime | None = None
    subfield: str | None = None
    # Lines from elsewhere that may name the AI used, such as commit trailers. Never stored.
    ai_lines: str = ""
    # Data tables that come with the record, by file name, such as those of a batch's objects.
    tables: Mapping[str, str] = field(default_factory=dict)


@dataclass(frozen=True, kw_only=True)
class Listing:
    """What is at the source now."""

    # Every record at the source, by record id, with its fingerprint.
    listed: dict[str, str | None]
    # Only the new and changed ones.
    changed: list[RawRecord]
    # How many people have contributed so far, if the source says. Never who they are.
    contributors: int | None = None
    # On a first run, the same count at the end of each past day, if it can be worked out.
    contributor_history: dict[date, int] = field(default_factory=dict)
    # How many different authors its papers name, where most papers are imports. Never who.
    authors_listed: int | None = None
    # The accounts each contribution credits, by record id, for every contribution listed and not
    # only the changed ones. Only used to work out totals during the run, never stored (§7.2).
    credits: dict[str, tuple[str, ...]] = field(default_factory=dict)
    # Anything a person should look at.
    warnings: list[str] = field(default_factory=list)
    # Declared AI that ai_models.yaml does not know, with how often. Never stored (spec.md §7.1).
    unknown_ai: dict[str, int] = field(default_factory=dict)


class Adapter(Protocol):
    def fetch(
        self,
        source: Source,
        known: Mapping[str, str | None],
        client: httpx.Client,
        now: datetime,
    ) -> Listing: ...

    def to_records(self, source: Source, raw: RawRecord) -> Iterator[Record]: ...
