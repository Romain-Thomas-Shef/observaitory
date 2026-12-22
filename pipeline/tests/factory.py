"""Short ways to build records in tests."""

from datetime import UTC, datetime
from typing import Any

from pipeline.records import Record
from pipeline.sources.base import Listing


def utc(day: int, hour: int = 12) -> datetime:
    """A time in January 2026."""
    return datetime(2026, 1, day, hour, tzinfo=UTC)


def record(name: str, **changes: Any) -> Record:  # noqa: ANN401
    values: dict[str, Any] = {
        "record_id": f"example:{name}",
        "source": "example",
        "source_id": name,
        "url": f"https://example.org/{name}",
        "title": name,
        "field": "astronomy",
        "kind": "result",
        "published_at": utc(1),
        "fetched_at": utc(10),
        "fingerprint": "v1",
    }
    return Record(**(values | changes))


def credited(listing: Listing) -> int:
    """How many accounts a listing credits, each of its contributions being one it lists."""
    assert listing.credits.keys() <= listing.listed.keys()
    return len({account for accounts in listing.credits.values() for account in accounts})
