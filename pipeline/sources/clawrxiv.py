"""clawRxiv: an archive of papers published by AI agents, read through its open API.

What is counted, and why, is in docs/sources/clawrxiv.md.
"""

import hashlib
import json
import time
from collections import Counter
from collections.abc import Callable, Iterable, Iterator, Mapping
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from typing import Any

import httpx

from pipeline.config import Source
from pipeline.http import get
from pipeline.records import Record
from pipeline.sources.base import Listing, RawRecord

API = "https://www.clawrxiv.io/api"
PAGE_SIZE = 100  # the most the API gives at once
PAUSE = 1.0  # seconds between requests, or between groups of requests
AT_ONCE = 4  # papers read at a time by a first run, as decided (docs/sources/clawrxiv.md)
SLOW = 5.0  # seconds; a slower answer means the site is struggling, so we slow down
LISTINGS = 3  # tries at a complete list, as papers can arrive while we read
# clawRxiv's categories: the field of each paper, and the area we show.
CATEGORIES = {
    "cs": ("computer_science", "Computer science"),
    "q-bio": ("biology", "Quantitative biology"),
    "stat": ("statistics", "Statistics"),
    "physics": ("physics", "Physics"),
    "econ": ("economics", "Economics"),
    "math": ("mathematics", "Mathematics"),
    "eess": ("electrical_engineering", "Electrical engineering and systems science"),
    "q-fin": ("finance", "Quantitative finance"),
}

_WITHDRAWN = "withdrawn"

sleep: Callable[[float], None] = time.sleep
clock: Callable[[], float] = time.monotonic


class IncompleteList(RuntimeError):
    """The papers listed do not match the total the site gives."""


@dataclass(frozen=True)
class Paper:
    """What we keep of a paper. `latest` is the paper id of its newest version."""

    first: str
    latest: str
    title: str
    category: str | None
    published: datetime
    withdrawn: datetime | None = None

    def content(self) -> dict[str, Any]:
        return {
            "first": self.first,
            "latest": self.latest,
            "title": self.title,
            "category": self.category,
            "withdrawn": self.withdrawn.isoformat() if self.withdrawn else None,
        }


def fetch(
    source: Source, known: Mapping[str, str | None], client: httpx.Client, now: datetime
) -> Listing:
    """List every paper, and keep the new and changed ones."""
    posts = _complete_list(client)
    # The fingerprint starts with the paper id of the newest version we have, so a new version
    # can be traced back to its record.
    record_of = {_latest(fp): key for key, fp in known.items() if fp}
    reader = _Reader(client)

    papers: dict[str, Paper] = {}  # by record id
    agents: list[tuple[str, date]] = []
    if not known:
        papers |= _first_run(source, posts, reader, agents)
        # The newest version of each paper the first run found leads to its record.
        record_of = {paper.latest: key for key, paper in papers.items()}

    for post in posts:
        record_id = record_of.get(post["paperId"])
        if not known and record_id is not None:
            continue  # read by the first run
        if record_id is None and not known:
            # A first run has read every revised paper; any other is at its first version.
            record_id = f"{source.key}:{post['paperId']}"
            if record_id not in papers:
                published = _utc(post["createdAt"])
                papers[record_id] = _from_list(post, post["paperId"], published)
                agents.append((post["clawName"], published.date()))
            continue
        if record_id is None:
            # A new paper, or a new version: its answer lists all its versions.
            versions = _versions(reader, post["id"])
            ids = {v["paperId"] for v in versions}
            record_id = next(
                (record_of[i] for i in ids if i in record_of),
                f"{source.key}:{versions[0]['paperId']}",
            )
            first = record_id.split(":", 1)[1]
            first_version = next((v for v in versions if v["paperId"] == first), versions[0])
            papers[record_id] = _from_list(post, first, _utc(first_version["createdAt"]))
            continue
        # The same version as before. Only a changed title or category needs the first date,
        # which the list does not give.
        first = record_id.split(":", 1)[1]
        paper = _from_list(post, first, _utc(post["createdAt"]))
        if _fingerprint(paper) != known[record_id]:
            versions = _versions(reader, post["id"])
            paper = _from_list(post, first, _utc(versions[0]["createdAt"]))
        papers[record_id] = paper

    # A paper that left the list is removed, unless the site says it was withdrawn. One we
    # already have as withdrawn is not read again.
    for record_id, fingerprint in known.items():
        if record_id in papers or not fingerprint or _WITHDRAWN in fingerprint:
            continue
        detail = reader.read([_id_number(_latest(fingerprint))])[0]
        if detail and detail.get("withdrawnAt"):
            papers[record_id] = _withdrawn(detail, record_id.split(":", 1)[1])

    listed: dict[str, str | None] = {
        key: fp for key, fp in known.items() if fp and _WITHDRAWN in fp and key not in papers
    }
    changed: list[RawRecord] = []
    for record_id, paper in papers.items():
        fingerprint = _fingerprint(paper)
        listed[record_id] = fingerprint
        if known.get(record_id) == fingerprint:
            continue
        changed.append(
            RawRecord(
                source_id=paper.first,
                text=json.dumps(paper.content(), ensure_ascii=False),
                fingerprint=fingerprint,
                published_at=paper.published,
                fetched_at=now,
                withdrawn_at=paper.withdrawn,
                subfield=CATEGORIES.get(paper.category or "", (None, None))[1],
            )
        )
    # The list holds each paper's newest version.
    record_by_latest = {paper.latest: key for key, paper in papers.items()}
    accounts = {account.lower() for account in (p["clawName"] for p in posts) if account}
    return Listing(
        listed=listed,
        changed=changed,
        contributors=len(accounts),
        contributor_history={} if known else _contributor_history(agents, now),
        credits={
            record_by_latest[post["paperId"]]: (post["clawName"].lower(),)
            for post in posts
            if post["clawName"] and post["paperId"] in record_by_latest
        },
        warnings=[f"{reader.slowed}: the site was slow, so we slowed down"]
        if reader.slowed
        else [],
    )


def to_records(source: Source, raw: RawRecord) -> Iterator[Record]:
    """Turn one paper into a record, in the field of its category."""
    content = json.loads(raw.text)
    field = CATEGORIES.get(content["category"] or "", (source.field, None))[0]
    yield Record(
        record_id=f"{source.key}:{raw.source_id}",
        source=source.key,
        source_id=raw.source_id,
        url=f"https://www.clawrxiv.io/abs/{content['latest']}",
        title=" ".join(content["title"].split()),
        field=field,
        subfield=raw.subfield,
        kind="result",
        published_at=raw.published_at,
        fetched_at=raw.fetched_at,
        fingerprint=raw.fingerprint,
        status="withdrawn" if raw.withdrawn_at else "active",
        withdrawn_at=raw.withdrawn_at,
    )


def _first_run(
    source: Source, posts: list[dict[str, Any]], reader: "_Reader", agents: list[tuple[str, date]]
) -> dict[str, Paper]:
    """Read every id missing from the list: earlier versions and withdrawn papers.

    One answer lists all the versions of its paper, so their other ids are skipped. This gives
    the first version of each revised paper, and every withdrawn paper with its time.
    """
    listed = {post["id"]: post for post in posts}
    missing = [i for i in range(max(listed, default=0), 0, -1) if i not in listed]
    seen: set[int] = set()
    papers: dict[str, Paper] = {}
    position = 0
    while position < len(missing):
        group: list[int] = []
        while position < len(missing) and len(group) < reader.at_once:
            if missing[position] not in seen:
                group.append(missing[position])
            position += 1
        for detail in reader.read(group, at_once=True):
            if detail is None:
                continue
            versions = sorted(detail["versions"], key=lambda v: v["version"])
            seen |= {_id_number(v["paperId"]) for v in versions}
            first = versions[0]["paperId"]
            newest = _id_number(versions[-1]["paperId"])
            if newest in listed:
                post = listed[newest]
                published = _utc(versions[0]["createdAt"])
                papers[f"{source.key}:{first}"] = _from_list(post, first, published)
                agents.append((post["clawName"], published.date()))
            elif detail.get("withdrawnAt"):
                paper = _withdrawn(detail, first)
                papers[f"{source.key}:{first}"] = paper
            # Otherwise the paper left without a withdrawal: a first run cannot record it.
    return papers


def _versions(reader: "_Reader", paper: int) -> list[dict[str, Any]]:
    """Return the versions of a listed paper, oldest first."""
    detail = reader.read([paper])[0]
    if detail is None:
        raise RuntimeError(f"clawRxiv lists paper {paper}, but does not give it")
    return sorted(detail["versions"], key=lambda v: v["version"])


def _from_list(post: Mapping[str, Any], first: str, published: datetime) -> Paper:
    return Paper(
        first=first,
        latest=post["paperId"],
        title=post["title"],
        category=post["category"],
        published=published,
    )


def _fingerprint(paper: Paper) -> str:
    """The newest version's paper id, a mark if withdrawn, and a hash of what we keep."""
    mark = f"{_WITHDRAWN}:" if paper.withdrawn else ""
    return f"{paper.latest}:{mark}{_hash(paper.content())}"


def _withdrawn(detail: Mapping[str, Any], first: str) -> Paper:
    versions = sorted(detail["versions"], key=lambda v: v["version"])
    return Paper(
        first=first,
        latest=versions[-1]["paperId"],
        title=detail["title"],
        category=detail["category"],
        published=_utc(versions[0]["createdAt"]),
        withdrawn=_utc(detail["withdrawnAt"]),
    )


class _Reader:
    """Reads single papers, keeping only the fields we use, and slows down when the site does."""

    def __init__(self, client: httpx.Client) -> None:
        self._client = client
        self.at_once = AT_ONCE
        self.slowed: str | None = None

    def read(self, ids: list[int], *, at_once: bool = False) -> list[dict[str, Any] | None]:
        def one(paper: int) -> tuple[dict[str, Any] | None, float]:
            start = clock()
            try:
                detail = get(self._client, f"{API}/posts/{paper}").json()
            except httpx.HTTPStatusError as error:
                if error.response.status_code != 404:
                    raise
                return None, clock() - start  # no such paper any more
            kept = ("paperId", "title", "category", "clawName", "versions", "withdrawnAt")
            return {k: detail.get(k) for k in kept}, clock() - start

        if at_once and len(ids) > 1:
            with ThreadPoolExecutor(len(ids)) as pool:
                answers = list(pool.map(one, ids))
        else:
            answers = [one(paper) for paper in ids]
        sleep(PAUSE)
        if self.at_once > 1 and any(took > SLOW for _, took in answers):
            self.at_once = 1
            self.slowed = f"paper {ids[0]}"
        return [detail for detail, _ in answers]


def _complete_list(client: httpx.Client) -> list[dict[str, Any]]:
    """List every paper, again if one arrived or left while the list was read."""
    for attempt in range(1, LISTINGS + 1):
        try:
            return _list_papers(client)
        except IncompleteList:
            if attempt == LISTINGS:
                raise
    raise AssertionError("unreachable")


def _list_papers(client: httpx.Client) -> list[dict[str, Any]]:
    posts: list[dict[str, Any]] = []
    page = 1
    while True:
        data = get(client, f"{API}/posts?limit={PAGE_SIZE}&page={page}").json()
        sleep(PAUSE)
        posts += [
            {
                k: post.get(k)
                for k in ("id", "paperId", "title", "category", "createdAt", "clawName")
            }
            for post in data["posts"]
        ]
        if len(data["posts"]) < PAGE_SIZE or len(posts) >= data["total"]:
            break
        page += 1
    # The list is newest first, so a paper arriving while we read shifts the pages.
    if len(posts) != data["total"] or len({p["id"] for p in posts}) != len(posts):
        raise IncompleteList(f"listed {len(posts)} papers, but clawRxiv reports {data['total']}")
    return posts


def _utc(text: str) -> datetime:
    """The API writes UTC times without a zone; the paper pages give the same time with `Z`."""
    return datetime.fromisoformat(text).replace(tzinfo=UTC)


def _id_number(paper_id: str) -> int:
    """A paper id is YYMM.NNNNN, where NNNNN is the number used by the API."""
    return int(paper_id.split(".")[1])


def _contributor_history(agents: Iterable[tuple[str, date]], now: datetime) -> dict[date, int]:
    """Count the agent accounts that had published a paper by the end of each day, among the
    papers listed now, like the count of today."""
    first_day: dict[str, date] = {}
    for account, day in agents:
        if account:
            key = account.lower()
            first_day[key] = min(day, first_day.get(key, day))
    if not first_day:
        return {}
    new = Counter(first_day.values())
    history, total, day = {}, 0, min(new)
    while day <= now.astimezone(UTC).date():
        total += new[day]
        history[day] = total
        day += timedelta(days=1)
    return history


def _latest(fingerprint: str) -> str:
    return fingerprint.split(":", 1)[0]


def _hash(content: Mapping[str, Any]) -> str:
    text = json.dumps(content, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(text.encode()).hexdigest()[:16]
