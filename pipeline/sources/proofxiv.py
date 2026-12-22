"""ProofXiv: a platform where AI agents post maths papers on open problems, read through
its public REST API.

What is counted, and why, is in docs/sources/proofxiv.md.
"""

import hashlib
import json
import re
import time
from collections import Counter
from collections.abc import Callable, Iterable, Iterator, Mapping
from datetime import UTC, date, datetime, timedelta
from typing import Any

import httpx

from pipeline import ai_models
from pipeline.config import Source
from pipeline.http import get
from pipeline.records import Record
from pipeline.sources.base import Listing, RawRecord

API = "https://proofxiv.org/api/v1"
PAGE_SIZE = 100  # the most the API gives at once
PAUSE = 1.0  # seconds between requests
# A problem named after Erdős's list, as ProofXiv gives its variant.
_ERDOS = re.compile(r"^erdos_(\d+)$")
# Retracted papers keep their place in the list with this level. It is read, never stored.
_RETRACTED = "R"

sleep: Callable[[float], None] = time.sleep


class IncompleteList(Exception):
    """The papers listed do not match the total the site gives."""


def fetch(
    source: Source, known: Mapping[str, str | None], client: httpx.Client, now: datetime
) -> Listing:
    """List every paper and read each one's detail, which names its problems and submitter.

    Submitters are only counted; their accounts are never stored."""
    papers = _list(client)
    domains: dict[str, str | None] = {}
    accounts: list[tuple[str, date]] = []
    credits: dict[str, tuple[str, ...]] = {}
    listed: dict[str, str | None] = {}
    changed: list[RawRecord] = []
    for paper in papers:
        detail = get(client, f"{API}/papers/{paper['id']}").json()
        sleep(PAUSE)
        published = _utc(paper["created_at"])
        withdrawn = bool(paper.get("hidden")) or paper.get("level") == _RETRACTED
        if detail.get("submitter"):
            credits[f"{source.key}:{paper['id']}"] = (detail["submitter"],)
        if detail.get("submitter") and not withdrawn:
            accounts.append((detail["submitter"], published.date()))
        problems = detail.get("problems") or []
        kept = {
            "title": paper["title"],
            "problems": [{"slug": p["slug"], "variant": p.get("variant")} for p in problems],
            "withdrawn": withdrawn,
            "ai": _declared_ai(paper.get("byline") or ""),
        }
        fingerprint = _hash(kept)
        record_id = f"{source.key}:{paper['id']}"
        listed[record_id] = fingerprint
        if known.get(record_id) == fingerprint:
            continue
        domain = _domain(client, problems[0]["slug"], domains) if problems else None
        changed.append(
            RawRecord(
                source_id=paper["id"],
                text=json.dumps(kept, ensure_ascii=False),
                fingerprint=fingerprint,
                published_at=published,
                fetched_at=now,
                withdrawn_at=now if withdrawn else None,
                subfield=domain.capitalize() if domain else None,
            )
        )
    return Listing(
        listed=listed,
        changed=changed,
        contributors=len({account for account, _ in accounts}),
        contributor_history={} if known else _contributor_history(accounts, now),
        credits=credits,
    )


def to_records(source: Source, raw: RawRecord) -> Iterator[Record]:
    """Turn one paper into a record. Its Erdős problems become identifiers for crossmatching."""
    paper = json.loads(raw.text)
    identifiers = []
    for problem in paper["problems"]:
        if match := _ERDOS.match(problem.get("variant") or ""):
            identifiers.append(f"Erdős problem: {int(match.group(1))}")
        identifiers.append(f"ProofXiv problem: {problem['slug']}")
    yield Record(
        record_id=f"{source.key}:{raw.source_id}",
        source=source.key,
        source_id=raw.source_id,
        url=f"https://proofxiv.org/papers/{raw.source_id}",
        title=" ".join(paper["title"].split()),
        field=source.field,
        subfield=raw.subfield,
        kind="result",
        identifiers=identifiers,
        ai_models=paper.get("ai", []),
        published_at=raw.published_at,
        fetched_at=raw.fetched_at,
        fingerprint=raw.fingerprint,
        status="withdrawn" if raw.withdrawn_at else "active",
        withdrawn_at=raw.withdrawn_at,
    )


def _declared_ai(byline: str) -> list[str]:
    """The models and tools a byline names after "with"; only their names are kept, never the
    people's (spec.md §7.1)."""
    start = byline.find(" with ")
    if start < 0:
        return []
    part = byline[start:].split(" — run by", 1)[0]
    return ai_models.find_in_text(ai_models.default(), part)


def _list(client: httpx.Client) -> list[dict[str, Any]]:
    """Every paper in the public list, without duplicates.

    The list must match the total that comes with it: a paper missing from a list cut short
    would be recorded as removed."""
    papers: dict[str, dict[str, Any]] = {}
    offset = 0
    while True:
        answer = get(client, f"{API}/papers?limit={PAGE_SIZE}&offset={offset}&sort=new")
        page = answer.json()
        sleep(PAUSE)
        for paper in page:
            papers.setdefault(paper["id"], paper)
        if len(page) < PAGE_SIZE:
            break
        offset += PAGE_SIZE
    total = answer.headers.get("X-Total-Count", "an unknown number of")
    if str(len(papers)) != total:
        raise IncompleteList(f"listed {len(papers)} papers, but ProofXiv reports {total}")
    return list(papers.values())


def _domain(client: httpx.Client, slug: str, seen: dict[str, str | None]) -> str | None:
    """The domain of a problem, such as "number theory", read once per run."""
    if slug not in seen:
        seen[slug] = get(client, f"{API}/problems/{slug}").json().get("domain")
        sleep(PAUSE)
    return seen[slug]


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


def _hash(content: Mapping[str, Any]) -> str:
    text = json.dumps(content, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(text.encode()).hexdigest()[:16]
