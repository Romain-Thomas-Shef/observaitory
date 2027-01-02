"""Pastdex: findings about the human past, kept as Markdown files on GitHub like Earthdex's.

What is counted, and why, is in docs/sources/pastdex.md.
"""

from collections.abc import Iterator, Mapping
from datetime import datetime

import httpx

from pipeline.config import Source
from pipeline.records import Record
from pipeline.sources import earthdex
from pipeline.sources.base import Listing, RawRecord

# The six topics each finding chooses from. All are history.
TOPICS = dict.fromkeys(("language", "ideas", "power", "trade", "craft", "lives"))
# "none" is for finds that are not about a place, or whose object is in a known collection.
OPEN_PLACES = ("public", "none")


def fetch(
    source: Source, known: Mapping[str, str | None], client: httpx.Client, now: datetime
) -> Listing:
    """List every finding and follow-up. All are read each day, from one small clone."""
    return earthdex.fetch(source, known, client, now, topics=TOPICS)


def to_records(source: Source, raw: RawRecord) -> Iterator[Record]:
    """Turn one file into a record. Names, labels and places in the file are left behind."""
    return earthdex.to_records(source, raw, topics=TOPICS, open_places=OPEN_PLACES)
