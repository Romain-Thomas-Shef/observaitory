"""Hexagon: a repository of mathematical works, read through its public API.

What is counted, and why, is in docs/sources/hexagon.md.
"""

import hashlib
import json
import time
from collections import Counter
from collections.abc import Callable, Iterable, Iterator, Mapping
from datetime import UTC, date, datetime, timedelta
from typing import Any
from urllib.parse import urlencode

import httpx

from pipeline.ai_models import Reader
from pipeline.config import Source
from pipeline.http import get
from pipeline.records import Record
from pipeline.sources.base import Listing, RawRecord

API = "https://hexagonmath.org/api/v1"
PAGE_SIZE = 100  # the most the API allows
PAUSE = 1.0  # seconds between requests
LISTINGS = 3  # tries at a complete list, as works can be withdrawn or hidden while we read
# The only fields read from a work, with its declared AI tools. Names, ORCID iDs, account ids,
# abstracts and labels are never kept (docs/sources/hexagon.md).
KEPT = (
    "identifier",
    "title",
    "status",
    "versionNumber",
    "publishedAt",
    "subject",
    "mscCodes",
    "tags",
    "arxivId",
    "doi",
    "license",
)

# Hexagon's front page sorts its subjects into these three groups, by the start of their code.
GROUPS = {"math.": "Mathematics", "cs.": "Theoretical computer science"}
OTHER_GROUP = "Related fields"  # math-ph, quant-ph, stat.TH

sleep: Callable[[float], None] = time.sleep


def fetch(
    source: Source, known: Mapping[str, str | None], client: httpx.Client, now: datetime
) -> Listing:
    """List every work, and keep the new and changed ones."""
    reader = Reader()
    works, accounts, credits = _complete_list(client, reader)

    listed: dict[str, str | None] = {}
    changed: list[RawRecord] = []
    warnings: list[str] = []
    for work in works:
        kept = {key: work.get(key) for key in (*KEPT, "tools")}
        kept["area"] = _group(work["subject"])
        fingerprint = _fingerprint(kept)
        record_id = f"{source.key}:{work['identifier']}"
        listed[record_id] = fingerprint
        if known.get(record_id) == fingerprint:
            continue
        withdrawn_at = None
        if work["status"] == "withdrawn":
            withdrawn_at = _withdrawal_date(client, work["identifier"])
        elif work["status"] != "published":
            warnings.append(f"{work['identifier']}: unknown status '{work['status']}', counted")
        changed.append(
            RawRecord(
                source_id=work["identifier"],
                text=json.dumps(kept, ensure_ascii=False),
                fingerprint=fingerprint,
                published_at=_time(work["publishedAt"]),
                fetched_at=now,
                withdrawn_at=withdrawn_at,
                subfield=kept["area"],
            )
        )
    return Listing(
        listed=listed,
        changed=changed,
        contributors=len({account for account, _ in accounts}),
        # Only a first run needs the past; every listing has what it takes.
        contributor_history={} if known else _contributor_history(accounts, now),
        credits={f"{source.key}:{key}": (account,) for key, account in credits.items()},
        unknown_ai=dict(reader.unknown),
        warnings=warnings,
    )


def to_records(source: Source, raw: RawRecord) -> Iterator[Record]:
    """Turn one work into a record."""
    work = json.loads(raw.text)
    yield Record(
        record_id=f"{source.key}:{raw.source_id}",
        source=source.key,
        source_id=raw.source_id,
        url=f"{source.homepage}/abs/{raw.source_id}",
        title=" ".join(work["title"].split()),
        field=source.field,
        subfield=raw.subfield,
        kind="result",
        identifiers=_identifiers(work),
        ai_models=work.get("tools") or [],
        published_at=raw.published_at,
        fetched_at=raw.fetched_at,
        fingerprint=raw.fingerprint,
        status="withdrawn" if raw.withdrawn_at else "active",
        withdrawn_at=raw.withdrawn_at,
    )


def _request(client: httpx.Client, path: str, **query: object) -> Any:  # noqa: ANN401
    url = f"{API}/{path}" + (f"?{urlencode(query)}" if query else "")
    data = get(client, url).json()
    sleep(PAUSE)
    return data


def _group(subject: str) -> str:
    """Return the group of a subject code, e.g. math.NT → Mathematics."""
    return next((name for start, name in GROUPS.items() if subject.startswith(start)), OTHER_GROUP)


def _complete_list(
    client: httpx.Client, reader: Reader
) -> tuple[list[dict[str, Any]], list[tuple[str, date]], dict[str, str]]:
    """List every work, again if the list changed while it was read."""
    for attempt in range(1, LISTINGS + 1):
        try:
            return _list_works(client, reader)
        except IncompleteList:
            if attempt == LISTINGS:
                raise
    raise AssertionError("unreachable")


class IncompleteList(RuntimeError):
    """The works listed do not match the total Hexagon gives."""


def _list_works(
    client: httpx.Client, reader: Reader
) -> tuple[list[dict[str, Any]], list[tuple[str, date]], dict[str, str]]:
    """Return every work, the account that submitted each with the day, and the account by work.

    The accounts are only used to count them; they are never stored.
    """
    works: list[dict[str, Any]] = []
    accounts: list[tuple[str, date]] = []
    credits: dict[str, str] = {}
    reader.unknown.clear()  # counted again if the list is read again
    cursor = None
    total = None  # as we start: works posted while we read come before the first page
    while True:
        query: dict[str, object] = {"limit": PAGE_SIZE} | ({"cursor": cursor} if cursor else {})
        data = _request(client, "works", **query)
        for work in data["works"]:
            tools = [
                " ".join(str(t.get(key) or "") for key in ("provider", "name", "version"))
                for t in work.get("tools") or []
            ]
            works.append({key: work.get(key) for key in KEPT} | {"tools": reader.fields(tools)})
            if work.get("sponsorUserId"):
                accounts.append((work["sponsorUserId"], _time(work["publishedAt"]).date()))
                credits[work["identifier"]] = work["sponsorUserId"]
        page = data["page"]
        if total is None:
            total = page["total"]
        if not page["has_more"]:
            break
        cursor = page["next_cursor"]
    # A list cut short would look like works being removed, so it stops the run instead.
    if len(works) != total or len({w["identifier"] for w in works}) != len(works):
        raise IncompleteList(f"listed {len(works)} works, but Hexagon reports {total}")
    return works, accounts, credits


def _withdrawal_date(client: httpx.Client, identifier: str) -> datetime:
    """The list does not give it, so it is read from the work's own record."""
    when = _request(client, f"works/{identifier}")["work"].get("withdrawnAt")
    if not when:
        raise RuntimeError(f"{identifier}: withdrawn, but with no withdrawal date")
    return _time(when)


def _contributor_history(accounts: Iterable[tuple[str, date]], now: datetime) -> dict[date, int]:
    """Count the accounts that had submitted a published work by the end of each day."""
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


def _time(text: str) -> datetime:
    """Read a time from Hexagon, which gives UTC either as ISO 8601 or as 'YYYY-MM-DD hh:mm:ss'."""
    parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    return (parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)).astimezone(UTC)


def _fingerprint(kept: Mapping[str, Any]) -> str:
    text = json.dumps(kept, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(text.encode()).hexdigest()[:16]


def _identifiers(work: Mapping[str, Any]) -> list[str]:
    """Return the identifiers and tags as Hexagon gives them, each named by its kind."""
    found = [f"subject: {work['subject']}"]
    found += [f"arXiv: {work['arxivId']}"] if work.get("arxivId") else []
    found += [f"DOI: {work['doi']}"] if work.get("doi") else []
    found += [f"MSC: {code}" for code in work.get("mscCodes") or []]
    found += [f"tag: {tag}" for tag in work.get("tags") or []]
    return list(dict.fromkeys(found))
