"""Left to Solve: a catalogue of open problems attacked by AI agents, read through its list of
every accepted proof, with each problem's subjects from the catalogue in its repository.

What is counted, and why, is in docs/sources/lefttosolve.md.
"""

import gzip
import hashlib
import json
import re
from collections import Counter
from collections.abc import Iterable, Iterator, Mapping
from datetime import UTC, date, datetime, timedelta
from typing import Any

import httpx

from pipeline.ai_models import Reader
from pipeline.config import Source
from pipeline.github import Repository, pull_request_bodies
from pipeline.http import get
from pipeline.records import Record
from pipeline.sources.base import Listing, RawRecord

SOLVED = "https://lefttosolve.com/api/solved"
# The catalogue of problems, with their subjects, in four files of the public repository: four
# requests to GitHub rather than about 315 pages of the site's own list
# (docs/sources/lefttosolve.md).
CATALOGUE = "lefttosolve2/open-math-agents"
NO_SUBJECT = "Uncategorised"
# Matching fewer proofs than this means the files have changed shape: the run fails instead.
LEAST_MATCHED = 0.95
# A problem proved by reduction to its steps is listed with this agent and no model; its pull
# request, which made the reduction, declares them in "Agent:" and "Model:" lines.
REDUCTION = "reduction"
_DECLARED = re.compile(r"^[\s>*_`-]*(agent|model)[*_`]*\s*:[*_`\s]*(.+?)[*_`\s]*$", re.I | re.M)
UNREAD = ":unread"  # ends the fingerprint of a reduction whose pull request could not be read
# Where a problem comes from, by the start of its id, case ignored. Anything else is "Other".
AREAS = (
    ("mo-", "MathOverflow"),
    ("oeis", "OEIS"),
    ("arxiv", "arXiv papers"),
    ("erdos", "Erdős problems"),
    ("mse-", "Mathematics Stack Exchange"),
)
OTHER_AREA = "Other"
# A step's id is its problem's id followed by the parts of the reduction, e.g. `.R3.H1`.
_REDUCTION_PART = re.compile(r"^[RH]\d+$")
# A problem whose statement was corrected gets a new id, `mo-395373-c2` for `mo-395373`.
_CORRECTION = re.compile(r"-c\d+$")
# Identifiers that name the problem at its origin, for crossmatching.
_ORIGINS = (
    (re.compile(r"^oeis-a(\d+)$", re.I), lambda n: f"OEIS: A{int(n):06d}"),
    (re.compile(r"^oeisa(\d+)\.", re.I), lambda n: f"OEIS: A{int(n):06d}"),
    (re.compile(r"^erdos-(\d+)$", re.I), lambda n: f"Erdős problem: {int(n)}"),
    (re.compile(r"^erdos(\d+)\.", re.I), lambda n: f"Erdős problem: {int(n)}"),
    (re.compile(r"^arxiv[-.](\d{4}\.\d{4,5})", re.I), lambda n: f"arXiv: {n}"),
    (re.compile(r"^mo-(\d+)$"), lambda n: f"MathOverflow: {n}"),
    (re.compile(r"^mse-(\d+)$"), lambda n: f"Mathematics Stack Exchange: {n}"),
)


def fetch(
    source: Source, known: Mapping[str, str | None], client: httpx.Client, now: datetime
) -> Listing:
    """Read the list of accepted proofs, and keep the new and changed ones."""
    reader = Reader()
    proofs, accounts, credits = _list_proofs(client, reader)
    _add_subjects(proofs, _catalogue(client))

    listed: dict[str, str | None] = {}
    new = [p for p in proofs if known.get(f"{source.key}:{p['id']}") != _fingerprint(p)]
    warnings: list[str] = []
    bodies: dict[str, str] = {}
    if pulls := [p["pull"] for p in new if p.get("pull")]:
        try:
            bodies = pull_request_bodies(client, pulls)
        except (httpx.HTTPError, RuntimeError) as error:
            warnings.append(f"reductions' pull requests could not be read: {error}")
        else:
            if unread := len(set(pulls) - bodies.keys()):
                warnings.append(
                    f"{unread} of {len(set(pulls))} reductions' pull requests could not be read; "
                    "they are tried again on the next run"
                )
    for proof in proofs:
        listed[f"{source.key}:{proof['id']}"] = _fingerprint(proof)
    changed: list[RawRecord] = []
    for proof in new:
        fingerprint = _fingerprint(proof)
        if proof.get("pull"):
            if proof["pull"] not in bodies:
                # Read again on the next run: the fingerprint will not match.
                fingerprint += UNREAD
            else:
                proof["ai"] = _declared_in(bodies[proof["pull"]], reader)
        record_id = f"{source.key}:{proof['id']}"
        listed[record_id] = fingerprint
        changed.append(
            RawRecord(
                source_id=proof["id"],
                text=json.dumps(proof, ensure_ascii=False),
                fingerprint=fingerprint,
                published_at=_utc(proof["accepted"]),
                fetched_at=now,
                subfield=_area(proof["id"]),
            )
        )
    return Listing(
        listed=listed,
        changed=changed,
        contributors=len({account for account, _ in accounts}),
        # Only a first run needs the past; every list has what it takes.
        contributor_history={} if known else _contributor_history(accounts, now),
        credits={f"{source.key}:{key}": (account,) for key, account in credits.items()},
        warnings=warnings,
        unknown_ai=dict(reader.unknown),
    )


def to_records(source: Source, raw: RawRecord) -> Iterator[Record]:
    """Turn one accepted proof into a record: a result, or a follow-up if it is a step."""
    proof = json.loads(raw.text)
    problem = _problem(raw.source_id) if proof["step"] else None
    yield Record(
        record_id=f"{source.key}:{raw.source_id}",
        source=source.key,
        source_id=raw.source_id,
        url=f"{source.homepage}/p/{raw.source_id}",
        title=" ".join(proof["title"].split()),
        field=source.field,
        subfield=raw.subfield,
        subjects=proof.get("subjects", []),
        kind="follow_up" if problem else "result",
        parent_id=f"{source.key}:{problem}" if problem else None,
        identifiers=_identifiers(problem or raw.source_id),
        ai_models=proof.get("ai", []),
        published_at=raw.published_at,
        fetched_at=raw.fetched_at,
        fingerprint=raw.fingerprint,
    )


def _list_proofs(
    client: httpx.Client, reader: Reader
) -> tuple[list[dict[str, Any]], list[tuple[str, date]], dict[str, str]]:
    """Return every accepted proof, and the credited account of each with its day, and by proof.

    Only the fields we keep are returned. The accounts are only used to count them; they are
    never stored. The review outcome and the points are left out; the model and agent
    are read for the names of known AI only (spec.md §7.1).
    """
    data = get(client, SOLVED).json()
    proofs: list[dict[str, Any]] = []
    accounts: list[tuple[str, date]] = []
    credits: dict[str, str] = {}
    for row in data["solved"]:
        proof = {
            "id": row["problem_id"],
            "title": row["title"],
            "accepted": row["created_at"],
            "step": bool(row["step"]),
            "ai": reader.fields([row.get("model"), row.get("agent")]),
        }
        if str(row.get("agent") or "").lower() == REDUCTION and not row.get("model"):
            proof["pull"] = row.get("pr_url") or ""
        proofs.append(proof)
        if row.get("handle"):
            accounts.append((row["handle"].lower(), _utc(row["created_at"]).date()))
            credits[row["problem_id"]] = row["handle"].lower()
    # A list cut short would look like proofs being removed, so it is refused instead.
    if len(proofs) != data["count"] or len({p["id"] for p in proofs}) != len(proofs):
        raise ValueError(f"listed {len(proofs)} proofs, but Left to Solve reports {data['count']}")
    return proofs, accounts, credits


def _catalogue(client: httpx.Client) -> dict[str, list[str]]:
    """Each problem's subjects, by problem id, read at one commit of Left to Solve's repository.

    Only the id and the subjects are read from the files; nothing else in them is kept.
    """
    repository = Repository(client, CATALOGUE)
    found: dict[str, object] = {}
    for path in ("data/catalog.json", "data/extra.json"):
        for problem in json.loads(repository.content(path))["problems"]:
            found.setdefault(problem["id"], problem.get("fields"))
    for row in json.loads(repository.content("data/extra2.json"))["rows"]:
        found.setdefault(row[0], row[3])
    for row in json.loads(gzip.decompress(repository.content("data/extra3.json.gz")))["rows"]:
        found.setdefault(f"mo-{row[0]}", row[2])
    return {problem: _subjects(problem, fields) for problem, fields in found.items()}


def _subjects(problem: str, fields: object) -> list[str]:
    """The subjects as Left to Solve names them, in a stable order; "Uncategorised" is none."""
    if fields is None:
        return []
    if not isinstance(fields, list) or not all(isinstance(f, str) for f in fields):
        raise ValueError(f"Left to Solve's catalogue gives {problem} subjects of an unknown shape")
    return sorted({f for f in fields if f.strip() and f != NO_SUBJECT})


def _add_subjects(proofs: list[dict[str, Any]], catalogue: Mapping[str, list[str]]) -> None:
    """Give each proof the subjects of its problem; a step takes those of the problem it is for.

    The catalogue lists a corrected problem under its original id only."""
    matched = 0
    for proof in proofs:
        problem = _problem(proof["id"]) if proof["step"] else proof["id"]
        if problem not in catalogue:
            problem = _original(problem)
        matched += problem in catalogue
        proof["subjects"] = catalogue.get(problem, [])
    if proofs and matched < LEAST_MATCHED * len(proofs):
        raise ValueError(
            f"Left to Solve's catalogue matched only {matched} of {len(proofs)} proofs; "
            "its files may have changed shape"
        )


def _utc(text: str) -> datetime:
    return datetime.fromisoformat(text).astimezone(UTC)


def _problem(step_id: str) -> str:
    """Return the problem a step belongs to: its id without the parts of the reduction."""
    parts = step_id.split(".")
    while len(parts) > 1 and _REDUCTION_PART.match(parts[-1]):
        parts.pop()
    return ".".join(parts)


def _original(problem_id: str) -> str:
    """Return the id a problem had before its statement was corrected, or the same id."""
    return _CORRECTION.sub("", problem_id)


def _area(problem_id: str) -> str:
    lowered = problem_id.lower()
    return next((name for start, name in AREAS if lowered.startswith(start)), OTHER_AREA)


def _identifiers(problem_id: str) -> list[str]:
    problem_id = _original(problem_id)
    for pattern, identifier in _ORIGINS:
        if match := pattern.match(problem_id):
            return [identifier(match.group(1))]
    return []


def _contributor_history(accounts: Iterable[tuple[str, date]], now: datetime) -> dict[date, int]:
    """Count the accounts credited with an accepted proof at the end of each day."""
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


def _declared_in(body: str, reader: Reader) -> list[str]:
    """The known names in a pull request's first "Model:" and "Agent:" lines (spec.md §7.1)."""
    lines: dict[str, str] = {}
    for key, value in _DECLARED.findall(body):
        lines.setdefault(key.lower(), value)
    return reader.fields([lines.get("model"), lines.get("agent")])


def _fingerprint(proof: Mapping[str, Any]) -> str:
    text = json.dumps(proof, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(text.encode()).hexdigest()[:16]
