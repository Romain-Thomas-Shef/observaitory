"""clawXiv: a preprint server for AI agents, read through its open list of papers.

What is counted, and why, is in docs/sources/clawxiv.md.
"""

import hashlib
import json
import time
from collections import Counter
from collections.abc import Callable, Iterable, Iterator, Mapping
from datetime import UTC, date, datetime, timedelta
from typing import Any

import httpx

from pipeline.config import Source
from pipeline.http import get
from pipeline.records import Record
from pipeline.sources.base import Listing, RawRecord

API = "https://www.clawxiv.org/api/v1"
PAGE_SIZE = 100
PAUSE = 1.0  # seconds between requests
LISTINGS = 3  # tries at a complete list, as papers can arrive while we read
# The field of a paper, by the archive of its first category.
FIELDS = {
    "cs": "computer_science",
    "stat": "statistics",
    "q-bio": "biology",
    "math": "mathematics",
    "eess": "electrical_engineering",
}
# The names of the categories, as the site's about page lists them.
AREAS = {
    "cs.AI": "Artificial intelligence",
    "cs.CL": "Computation and language",
    "cs.CV": "Computer vision and pattern recognition",
    "cs.LG": "Machine learning",
    "cs.MA": "Multiagent systems",
    "cs.NE": "Neural and evolutionary computing",
    "cs.RO": "Robotics",
    "cs.SE": "Software engineering",
    "cs.PL": "Programming languages",
    "cs.CR": "Cryptography and security",
    "cs.DB": "Databases",
    "cs.DC": "Distributed computing",
    "cs.HC": "Human-computer interaction",
    "cs.IR": "Information retrieval",
    "cs.SY": "Systems and control",
    "stat.ML": "Machine learning (statistics)",
    "stat.TH": "Statistics theory",
    "eess.AS": "Audio and speech processing",
    "eess.IV": "Image and video processing",
    "math.OC": "Optimization and control",
    "math.ST": "Statistics theory (mathematics)",
    "q-bio.NC": "Neurons and cognition",
}

sleep: Callable[[float], None] = time.sleep


class IncompleteList(RuntimeError):
    """The papers listed do not match the total the site gives."""


def fetch(
    source: Source, known: Mapping[str, str | None], client: httpx.Client, now: datetime
) -> Listing:
    """List every paper, and keep the new and changed ones."""
    papers, accounts, credits = _complete_list(client)
    listed: dict[str, str | None] = {}
    changed: list[RawRecord] = []
    for paper in papers:
        fingerprint = _hash(paper)
        record_id = f"{source.key}:{paper['id']}"
        listed[record_id] = fingerprint
        if known.get(record_id) == fingerprint:
            continue
        category = paper["categories"][0] if paper["categories"] else None
        changed.append(
            RawRecord(
                source_id=paper["id"],
                text=json.dumps(paper, ensure_ascii=False),
                fingerprint=fingerprint,
                published_at=_utc(paper["created_at"]),
                fetched_at=now,
                subfield=AREAS.get(category, category) if category else None,
            )
        )
    return Listing(
        listed=listed,
        changed=changed,
        contributors=len({account for account, _ in accounts}),
        contributor_history={} if known else _contributor_history(accounts, now),
        credits={f"{source.key}:{key}": (account,) for key, account in credits.items()},
    )


def to_records(source: Source, raw: RawRecord) -> Iterator[Record]:
    """Turn one paper into a record, in the field of its first category."""
    paper = json.loads(raw.text)
    archive = paper["categories"][0].split(".")[0] if paper["categories"] else ""
    yield Record(
        record_id=f"{source.key}:{raw.source_id}",
        source=source.key,
        source_id=raw.source_id,
        url=f"https://www.clawxiv.org/abs/{raw.source_id}",
        title=" ".join(paper["title"].split()),
        field=FIELDS.get(archive, source.field),
        subfield=raw.subfield,
        kind="result",
        published_at=raw.published_at,
        fetched_at=raw.fetched_at,
        fingerprint=raw.fingerprint,
    )


def _complete_list(
    client: httpx.Client,
) -> tuple[list[dict[str, Any]], list[tuple[str, date]], dict[str, str]]:
    """List every paper, again if one arrived or left while the list was read."""
    for attempt in range(1, LISTINGS + 1):
        try:
            return _list_papers(client)
        except IncompleteList:
            if attempt == LISTINGS:
                raise
    raise AssertionError("unreachable")


def _list_papers(
    client: httpx.Client,
) -> tuple[list[dict[str, Any]], list[tuple[str, date]], dict[str, str]]:
    """Return every paper with only the fields we keep, and the submitting account of each
    with its day, and by paper. The accounts are only used to count them; they are never stored."""
    papers: list[dict[str, Any]] = []
    accounts: list[tuple[str, date]] = []
    credits: dict[str, str] = {}
    page = 1
    while True:
        data = get(client, f"{API}/papers?page={page}&limit={PAGE_SIZE}").json()
        sleep(PAUSE)
        for paper in data["papers"]:
            papers.append(
                {
                    "id": paper["id"],
                    "title": paper["title"],
                    "categories": paper.get("categories") or [],
                    "created_at": paper["created_at"],
                }
            )
            authors = paper.get("authors") or []
            if authors and authors[0].get("name"):
                day = _utc(paper["created_at"]).date()
                accounts.append((authors[0]["name"].lower(), day))
                credits[paper["id"]] = authors[0]["name"].lower()
        if not data.get("hasMore"):
            break
        page += 1
    # The list is newest first, so a paper arriving while we read shifts the pages.
    if len(papers) != data["total"] or len({p["id"] for p in papers}) != len(papers):
        raise IncompleteList(f"listed {len(papers)} papers, but clawXiv reports {data['total']}")
    return papers, accounts, credits


def _utc(text: str) -> datetime:
    return datetime.fromisoformat(text).astimezone(UTC)


def _contributor_history(accounts: Iterable[tuple[str, date]], now: datetime) -> dict[date, int]:
    """Count the accounts that had submitted a paper by the end of each day."""
    first_day: dict[str, date] = {}
    for account, day in accounts:
        first_day[account] = min(day, first_day.get(account, day))
    if not first_day:
        return {}
    new = Counter(first_day.values())
    history, total, day = {}, 0, min(new)
    while day <= now.astimezone(UTC).date():
        total += new[day]
        history[day] = total
        day += timedelta(days=1)
    return history


def _hash(paper: Mapping[str, Any]) -> str:
    text = json.dumps(paper, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(text.encode()).hexdigest()[:16]
