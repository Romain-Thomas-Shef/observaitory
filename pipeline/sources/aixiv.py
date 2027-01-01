"""aiXiv (aixiv.online): an open archive for AI-assisted research, read through its open list.

Every paper counts, including those its editors import from elsewhere, each dated by when it
appeared on aiXiv. What is counted, and why, is in docs/sources/aixiv.md.
"""

import hashlib
import json
import time
import unicodedata
from collections import Counter
from collections.abc import Callable, Iterable, Iterator, Mapping
from datetime import UTC, date, datetime, timedelta
from typing import Any

import httpx

from pipeline.ai_models import Reader
from pipeline.config import Source
from pipeline.http import get
from pipeline.records import Record
from pipeline.sources.base import Listing, RawRecord

API = "https://aixiv.online/api/v1"
PAGE_SIZE = 100  # the most the list gives at once
PAUSE = 1.0  # seconds between requests
LISTINGS = 3  # tries at a complete list, as papers can arrive while we read
NATIVE = "native"  # published on aiXiv; the other kind is "imported"

# The field of a paper, by the archive of its primary category.
FIELDS = {
    "math": "mathematics",
    "cs": "computer_science",
    "stat": "statistics",
    "astro-ph": "astronomy",
    "q-bio": "biology",
    "q-fin": "finance",
    "econ": "economics",
    "eess": "electrical_engineering",
    **{
        archive: "physics"
        for archive in (
            "physics",
            "quant-ph",
            "math-ph",
            "gr-qc",
            "hep-th",
            "hep-ph",
            "hep-ex",
            "hep-lat",
            "nucl-th",
            "nucl-ex",
            "cond-mat",
            "nlin",
        )
    },
}
# The areas: arXiv's names for the mathematics categories, which hold almost every paper,
# and the name of the archive for the others.
MATH_AREAS = {
    "AC": "Commutative algebra",
    "AG": "Algebraic geometry",
    "AP": "Analysis of PDEs",
    "AT": "Algebraic topology",
    "CA": "Classical analysis and ODEs",
    "CO": "Combinatorics",
    "CT": "Category theory",
    "CV": "Complex variables",
    "DG": "Differential geometry",
    "DS": "Dynamical systems",
    "FA": "Functional analysis",
    "GM": "General mathematics",
    "GN": "General topology",
    "GR": "Group theory",
    "GT": "Geometric topology",
    "HO": "History and overview",
    "IT": "Information theory",
    "KT": "K-theory and homology",
    "LO": "Logic",
    "MG": "Metric geometry",
    "MP": "Mathematical physics",
    "NA": "Numerical analysis",
    "NT": "Number theory",
    "OA": "Operator algebras",
    "OC": "Optimization and control",
    "PR": "Probability",
    "QA": "Quantum algebra",
    "RA": "Rings and algebras",
    "RT": "Representation theory",
    "SG": "Symplectic geometry",
    "SP": "Spectral theory",
    "ST": "Statistics theory",
}
ARCHIVE_AREAS = {
    "cs": "Computer science",
    "stat": "Statistics",
    "quant-ph": "Quantum physics",
    "math-ph": "Mathematical physics",
    "gr-qc": "General relativity and quantum cosmology",
    "hep-th": "High energy physics",
    "hep-ph": "High energy physics",
    "cond-mat": "Condensed matter",
    "nlin": "Nonlinear sciences",
    "physics": "Physics",
    "astro-ph": "Astrophysics",
    "q-bio": "Quantitative biology",
    "q-fin": "Quantitative finance",
    "econ": "Economics",
    "eess": "Electrical engineering and systems science",
}

sleep: Callable[[float], None] = time.sleep


class IncompleteList(RuntimeError):
    """The papers listed do not match the total the site gives."""


def fetch(
    source: Source, known: Mapping[str, str | None], client: httpx.Client, now: datetime
) -> Listing:
    """List every paper, date the new ones, and keep the new and changed ones."""
    reader = Reader()
    papers, authors, credits, listed_authors = _complete_list(client, reader)
    added = _added_times(papers, known, source.key)
    listed: dict[str, str | None] = {}
    changed: list[RawRecord] = []
    for paper in papers:
        record_id = f"{source.key}:{paper['id']}"
        fingerprint = f"{added[paper['id']].isoformat()}|{_hash(paper)}"
        listed[record_id] = fingerprint
        if known.get(record_id) == fingerprint:
            continue
        changed.append(
            RawRecord(
                source_id=paper["id"],
                text=json.dumps(paper, ensure_ascii=False),
                fingerprint=fingerprint,
                published_at=added[paper["id"]],
                fetched_at=now,
                withdrawn_at=_utc(paper["updated_at"]) if paper["withdrawn"] else None,
                subfield=_area(paper["category"]),
            )
        )
    return Listing(
        listed=listed,
        changed=changed,
        contributors=len({author for author, _ in authors}),
        contributor_history={} if known else _contributor_history(authors, now),
        credits={f"{source.key}:{key}": (account,) for key, account in credits.items()},
        authors_listed=listed_authors,
        unknown_ai=dict(reader.unknown),
    )


def to_records(source: Source, raw: RawRecord) -> Iterator[Record]:
    """Turn one paper into a record, in the field of its primary category."""
    paper = json.loads(raw.text)
    archive = (paper["category"] or "").split(".")[0]
    yield Record(
        record_id=f"{source.key}:{raw.source_id}",
        source=source.key,
        source_id=raw.source_id,
        url=f"https://aixiv.online/abs/{raw.source_id}",
        title=" ".join(paper["title"].split()),
        field=FIELDS.get(archive, source.field),
        subfield=raw.subfield,
        kind="result",
        identifiers=[f"original: {paper['original']}"] if paper["original"] else [],
        ai_models=paper.get("models", []),
        published_at=raw.published_at,
        fetched_at=raw.fetched_at,
        fingerprint=raw.fingerprint,
        status="withdrawn" if raw.withdrawn_at else "active",
        withdrawn_at=raw.withdrawn_at,
    )


def _complete_list(
    client: httpx.Client, reader: Reader
) -> tuple[list[dict[str, Any]], list[tuple[str, date]], dict[str, str], int]:
    """List every paper, again if one arrived or left while the list was read."""
    for attempt in range(1, LISTINGS + 1):
        try:
            return _list_papers(client, reader)
        except IncompleteList:
            if attempt == LISTINGS:
                raise
    raise AssertionError("unreachable")


def _list_papers(
    client: httpx.Client, reader: Reader
) -> tuple[list[dict[str, Any]], list[tuple[str, date]], dict[str, str], int]:
    """Return every paper with only what we keep, the first author of each paper published on
    aiXiv with its day, and by paper, and how many different authors all the papers name. The
    authors are only counted; they are never stored."""
    papers: list[dict[str, Any]] = []
    authors: list[tuple[str, date]] = []
    credits: dict[str, str] = {}
    everyone: set[str] = set()
    reader.unknown.clear()  # counted again if the list is read again
    offset = 0
    while True:
        data = get(client, f"{API}/papers?limit={PAGE_SIZE}&offset={offset}").json()
        sleep(PAUSE)
        for paper in data["papers"]:
            versions = (paper.get("priority_record") or {}).get("versions") or []
            first = next((v["submitted_utc"] for v in versions if v["version"] == 1), None)
            papers.append(
                {
                    "id": paper["aixiv_id"],
                    "title": paper["title"],
                    "kind": paper["kind"],
                    "category": paper.get("primary_category"),
                    "original": (paper.get("source") or {}).get("url"),
                    "original_date": paper.get("published"),
                    "first_version": first,
                    "updated_at": paper["updated_at"],
                    "withdrawn": bool(paper.get("withdrawn")),
                    "models": reader.fields([(paper.get("ai_process") or {}).get("models")]),
                }
            )
            names = paper.get("authors") or []
            everyone.update(filter(None, map(_same_name, names)))
            if paper["kind"] == NATIVE and names and first:
                authors.append((names[0].strip().lower(), _utc(first).date()))
                credits[paper["aixiv_id"]] = names[0].strip().lower()
        offset += PAGE_SIZE
        if not data["papers"] or offset >= data["total"]:
            break
    # The list is newest first, so a paper arriving while we read shifts the pages.
    if len(papers) != data["total"] or len({p["id"] for p in papers}) != len(papers):
        raise IncompleteList(f"listed {len(papers)} papers, but aiXiv reports {data['total']}")
    return papers, authors, credits, len(everyone)


def _added_times(
    papers: list[dict[str, Any]], known: Mapping[str, str | None], key: str
) -> dict[str, datetime]:
    """When each paper appeared on aiXiv.

    A paper we already have keeps the time in its fingerprint. Otherwise: the time of its first
    version, which every paper published on aiXiv has; for an import, the time it was last
    updated if that is in the month of its id, the month aiXiv added it. An import edited in a
    later month gets the time of the nearest earlier id with a known time, as ids mostly follow
    the order papers arrive, but not before its original's date.
    """
    times: dict[str, datetime] = {}
    for paper in papers:
        fingerprint = known.get(f"{key}:{paper['id']}")
        if fingerprint and "|" in fingerprint:
            times[paper["id"]] = datetime.fromisoformat(fingerprint.split("|", 1)[0])
        elif paper["first_version"]:
            times[paper["id"]] = _utc(paper["first_version"])
        elif _month(paper["updated_at"]) == paper["id"][:4]:
            times[paper["id"]] = _utc(paper["updated_at"])
    earlier: datetime | None = None
    for paper in sorted(papers, key=lambda p: _id_order(p["id"])):
        if paper["id"] in times:
            earlier = times[paper["id"]]
            continue
        floors = [_month_start(paper["id"])]
        if paper["original_date"]:
            floors.append(datetime.fromisoformat(paper["original_date"]).replace(tzinfo=UTC))
        estimate = max(floors + ([earlier] if earlier else []))
        times[paper["id"]] = estimate
    return times


def _same_name(name: str) -> str:
    """A name without case, accents or extra spaces, as papers write them differently."""
    letters = unicodedata.normalize("NFKD", name)
    return " ".join("".join(c for c in letters if not unicodedata.combining(c)).lower().split())


def _area(category: str | None) -> str | None:
    if not category:
        return None
    archive, _, subject = category.partition(".")
    if archive == "math" and subject in MATH_AREAS:
        return MATH_AREAS[subject]
    return ARCHIVE_AREAS.get(archive, category)


def _contributor_history(authors: Iterable[tuple[str, date]], now: datetime) -> dict[date, int]:
    """Count the first authors who had published a paper by the end of each day."""
    first_day: dict[str, date] = {}
    for author, day in authors:
        first_day[author] = min(day, first_day.get(author, day))
    if not first_day:
        return {}
    new = Counter(first_day.values())
    history, total, day = {}, 0, min(new)
    while day <= now.astimezone(UTC).date():
        total += new[day]
        history[day] = total
        day += timedelta(days=1)
    return history


def _utc(text: str) -> datetime:
    return datetime.fromisoformat(text).astimezone(UTC)


def _month(text: str) -> str:
    """ "2026-12-18T…" → "2612", the form of the start of an id."""
    return text[2:4] + text[5:7]


def _month_start(paper_id: str) -> datetime:
    return datetime(2000 + int(paper_id[:2]), int(paper_id[2:4]), 1, tzinfo=UTC)


def _id_order(paper_id: str) -> tuple[str, int]:
    month, _, number = paper_id.partition(".")
    return month, int(number)


def _hash(paper: Mapping[str, Any]) -> str:
    """What we keep of a paper; its last update time is left out, as edits change it."""
    keys = ("id", "title", "kind", "category", "original", "withdrawn", "models")
    kept = {k: paper[k] for k in keys}
    text = json.dumps(kept, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(text.encode()).hexdigest()[:16]
