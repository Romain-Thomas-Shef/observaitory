"""Palomar: a registry of Lean formalizations, read through its public data service.

What is counted, and why, is in docs/sources/palomar.md.
"""

import hashlib
import json
import sys
import time
from collections import Counter
from collections.abc import Callable, Iterable, Iterator, Mapping
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime, timedelta
from typing import Any
from urllib.parse import urlencode

import httpx
import yaml

from pipeline import ai_models
from pipeline.ai_models import Reader
from pipeline.config import Source
from pipeline.github import file_texts
from pipeline.http import get
from pipeline.records import Record
from pipeline.sources.base import Listing, RawRecord

DATA = "https://data.palomar-registry.org"
PAUSE = 1.0  # seconds after each request, before the next one in its place
RECORDS_AT_ONCE = 3  # full records read at the same time; the listing is read page by page
LISTINGS = 3  # tries at a complete list, as the registry can change while we read
# What we read from each project's files; it ends the fingerprint, so reading more re-reads every
# entry once. "ai1" added the declared AI; "ai2" reads long descriptions whole;
# "ai3" knows Claude Opus 5.6 and Sonnet 5.6.
READ = ":ai3"
UNREAD = ":ai-unread"  # ends the fingerprint of an entry whose declaration is to be read again
FILES_AT_ONCE = 50  # projects whose file is read in one query
PROGRESS = 300  # entries between two lines of progress, about every two minutes
FAILURES = 3  # full records that fail in a row before the others are left for the next run
LONGEST_FILE = 200_000  # characters of a formalization.yaml; real ones have a few thousand
# The group of an arXiv class, by the part before the dot. Anything else is "Other".
GROUPS = {
    "math": "Mathematics",
    "cs": "Computer science",
    "quant-ph": "Quantum physics",
    "math-ph": "Mathematical physics",
    "q-bio": "Quantitative biology",
    "q-fin": "Quantitative finance",
    "econ": "Economics",
    "stat": "Statistics",
    "nlin": "Nonlinear sciences",
    "gr-qc": "General relativity",
    "hep-th": "High energy physics",
    "physics": "Physics",
}
OTHER_GROUP = "Other"

sleep: Callable[[float], None] = time.sleep


class IncompleteList(RuntimeError):
    """The entries listed do not match the total the registry gives."""


def fetch(
    source: Source, known: Mapping[str, str | None], client: httpx.Client, now: datetime
) -> Listing:
    """List every entry, and keep the new and changed ones with the AI they declare."""
    entries, owners, credits = _complete_list(client)
    reader = Reader()

    listed: dict[str, str | None] = {}
    changed: list[RawRecord] = []
    new: list[dict[str, Any]] = []
    warnings: list[str] = []
    for entry in entries:
        if entry["status"] != "registered":
            warnings.append(f"{entry['id']}: unknown status '{entry['status']}', counted")
        record_id = f"{source.key}:{entry['id']}"
        entry["fingerprint"] = _fingerprint(entry)  # before its title may be put back whole
        listed[record_id] = entry["fingerprint"] + READ
        if known.get(record_id) != listed[record_id]:
            new.append(entry)

    declarations = _declarations(client, new, warnings)
    for entry in new:
        record_id = f"{source.key}:{entry['id']}"
        seen = entry.pop("fingerprint")
        fingerprint = seen + READ
        if entry["id"] in declarations:
            entry["ai"] = _declared_ai(declarations[entry["id"]], reader)
        else:
            # Read again on the next run, as the fingerprint will not match. Until then, an entry
            # that is otherwise the same stays as it was stored.
            fingerprint = seen + UNREAD
            if known.get(record_id) in (seen, fingerprint):
                listed[record_id] = known[record_id]
                continue
        listed[record_id] = fingerprint
        if entry.pop("shortened"):
            raise RuntimeError(f"{entry['id']}: its whole title could not be read")
        for field in ("source", "copies"):
            entry.pop(field)
        changed.append(
            RawRecord(
                source_id=entry["id"],
                text=json.dumps(entry, ensure_ascii=False),
                fingerprint=fingerprint,
                published_at=_registered(entry["id"]),
                fetched_at=now,
                subfield=_group(entry["arxiv"]),
            )
        )
    return Listing(
        listed=listed,
        changed=changed,
        contributors=len({owner for owner, _ in owners}),
        # Only a first run needs the past; every listing has what it takes.
        contributor_history={} if known else _contributor_history(owners, now),
        credits={f"{source.key}:{key}": (account,) for key, account in credits.items()},
        warnings=warnings,
        unknown_ai=dict(reader.unknown),
    )


def to_records(source: Source, raw: RawRecord) -> Iterator[Record]:
    """Turn one entry into a record."""
    entry = json.loads(raw.text)
    yield Record(
        record_id=f"{source.key}:{raw.source_id}",
        source=source.key,
        source_id=raw.source_id,
        url=f"{source.homepage}/entry?id={raw.source_id}",
        title=" ".join(entry["title"].split()),
        field=source.field,
        subfield=raw.subfield,
        kind="result",
        identifiers=[f"arXiv class: {c}" for c in entry["arxiv"]]
        + [f"MSC: {c}" for c in entry["msc"]],
        ai_models=entry.get("ai", []),
        published_at=raw.published_at,
        fetched_at=raw.fetched_at,
        fingerprint=raw.fingerprint,
    )


def _request(client: httpx.Client, path: str, **query: object) -> Any:  # noqa: ANN401
    url = f"{DATA}/{path}" + (f"?{urlencode(query)}" if query else "")
    try:
        return get(client, url).json()
    finally:
        sleep(PAUSE)


def _complete_list(
    client: httpx.Client,
) -> tuple[list[dict[str, Any]], list[tuple[str, date]], dict[str, str]]:
    """List every entry, again if the registry changed while it was read."""
    for attempt in range(1, LISTINGS + 1):
        try:
            return _list_entries(client)
        except IncompleteList:
            if attempt == LISTINGS:
                raise
        except httpx.HTTPStatusError as error:
            # 409: the registry changed under the cursor, which must be dropped.
            if error.response.status_code != 409 or attempt == LISTINGS:
                raise
    raise AssertionError("unreachable")


def _list_entries(
    client: httpx.Client,
) -> tuple[list[dict[str, Any]], list[tuple[str, date]], dict[str, str]]:
    """Return every entry, and the owner of each one's repository with its day, and by entry.

    Only the fields we need are returned. The owners are only used to count them, and the
    repositories to read what they declare; neither is stored.
    """
    entries: list[dict[str, Any]] = []
    owners: list[tuple[str, date]] = []
    credits: dict[str, str] = {}
    cursor = None
    while True:
        query: dict[str, object] = {"order": "registered"} | ({"cursor": cursor} if cursor else {})
        data = _request(client, "api/v1/results", **query)
        for entry in data["entries"]:
            classes = entry.get("classification") or {}
            entries.append(
                {
                    "id": entry["id"],
                    "version": entry["version"],
                    "status": entry["status"],
                    "title": entry["title"],
                    "arxiv": classes.get("arxiv") or [],
                    "msc": classes.get("msc2020") or [],
                    "shortened": bool(entry.get("abbreviated")),
                    "source": entry.get("source") or {},
                    "copies": (entry.get("preservation") or {}).get("repositories") or [],
                }
            )
            repository = (entry.get("source") or {}).get("repository")
            if repository:
                owner = repository.split("/")[0].lower()
                owners.append((owner, _registered(entry["id"]).date()))
                credits[entry["id"]] = owner
        if not data["next"]:
            break
        cursor = data["next"]
    total = data["totals"]["results"]
    # A list cut short would look like entries being removed, so it is read again instead.
    if len(entries) != total or len({e["id"] for e in entries}) != len(entries):
        raise IncompleteList(f"listed {len(entries)} entries, but Palomar reports {total}")
    return entries, owners, credits


def _declarations(
    client: httpx.Client, entries: list[dict[str, Any]], warnings: list[str]
) -> dict[str, str | None]:
    """Return the `formalization.yaml` of each entry's project, by entry id.

    None if neither the project nor Palomar's copy of it has the file. An entry is left out if it
    could not be read this time. The entry's full record says where the file is, and has whole the
    title that the listing may shorten, which is put back here.
    """
    paths: dict[str, str | None] = {}
    failures = shown = 0

    def read(entry: dict[str, Any]) -> dict[str, Any] | None:
        try:
            return _request(client, f"entries/{entry['id']}-v{entry['version']}.json")
        except (httpx.HTTPError, ValueError):
            return None

    with ThreadPoolExecutor(RECORDS_AT_ONCE) as pool:
        for start in range(0, len(entries), RECORDS_AT_ONCE):
            # Only a run that reads many entries, such as the first one, says how far it is.
            if start >= shown and len(entries) > PROGRESS:
                print(f"palomar: {start:,} of {len(entries):,} entries read", file=sys.stderr)
                shown += PROGRESS
            batch = [
                entry
                for entry in entries[start : start + RECORDS_AT_ONCE]
                # A shortened title cannot be stored, so those records are always asked for.
                if failures < FAILURES or entry["shortened"]
            ]
            for entry, record in zip(batch, pool.map(read, batch), strict=True):
                if record is None:
                    failures += 1
                    continue
                failures = 0
                if entry["shortened"]:
                    entry["title"], entry["shortened"] = str(record["title"]), False
                paths[entry["id"]] = record["formalization"].get("formalization_metadata_path")

    def place(entry: dict[str, Any], *, copy: bool) -> tuple[str, str, str] | None:
        repository, commit = entry["source"].get("repository"), entry["source"].get("commit")
        if copy:
            repository = next(
                (
                    c["fork_repository"]
                    for c in entry["copies"]
                    if (c["source_repository"], c["commit"]) == (repository, commit)
                ),
                None,
            )
        path = paths[entry["id"]]
        return (repository, commit, path) if repository and commit and path else None

    found: dict[str, str | None] = {}
    left = [entry for entry in entries if entry["id"] in paths]
    try:
        for copy in (False, True):
            gone = []
            for start in range(0, len(left), FILES_AT_ONCE):
                places = {e["id"]: place(e, copy=copy) for e in left[start : start + FILES_AT_ONCE]}
                texts = file_texts(client, [p for p in places.values() if p])
                for entry in left[start : start + FILES_AT_ONCE]:
                    where = places[entry["id"]]
                    if where and where not in texts:
                        continue
                    text = texts[where] if where else None
                    if text is None and not copy:
                        gone.append(entry)
                    else:
                        found[entry["id"]] = text
            left = gone
    except (httpx.HTTPError, RuntimeError) as error:
        warnings.append(f"projects' declarations could not be read: {error}")
    if unread := len(entries) - len(found):
        warnings.append(
            f"what {unread} of {len(entries)} projects declare could not be read; they are tried "
            "again on the next run"
        )
    return found


def _declared_ai(text: str | None, reader: Reader) -> list[str]:
    """The names of the AI in a `formalization.yaml`, which also names people: only names in the
    list are kept. A project made only by hand names none."""
    try:
        content = yaml.safe_load(text) if text and len(text) <= LONGEST_FILE else None
        methods = content["automation"]["methods"] if content else []
    except (yaml.YAMLError, RecursionError, ValueError, KeyError, TypeError):
        return []
    names: list[str] = []
    used = False
    for method in methods if isinstance(methods, list) else [methods]:
        if not isinstance(method, dict) or method.get("method") == "manual":
            continue
        used = True
        found = reader.fields(_texts(method.get("models")))
        # A framework is often described rather than named, so one we do not know is not an AI we
        # do not know: a reader of its own forgets it.
        found += [n for n in Reader().fields(_texts(method.get("framework"))) if _is_name(n)]
        if not any(map(_is_name, found)):
            found += reader.text("\n".join(_texts(method.get("tool_setup"))))
        names += found
    named = [n for n in dict.fromkeys(names) if n != ai_models.NOT_NAMED]
    return named or ([ai_models.NOT_NAMED] if used else [])


def _is_name(name: str) -> bool:
    return name not in (ai_models.NOT_NAMED, ai_models.OTHER)


def _texts(value: object) -> list[str]:
    """A field that may hold one text or a list of them."""
    return [v for v in (value if isinstance(value, list) else [value]) if isinstance(v, str)]


def _registered(entry_id: str) -> datetime:
    """The day of first registration is part of the id: PALOMAR-YYYY-MM-DD-NNNNNN."""
    return datetime.fromisoformat(entry_id.split("-", 1)[1][:10]).replace(tzinfo=UTC)


def _group(classes: list[str]) -> str | None:
    """Return the group of the first arXiv class, e.g. math.CA → Mathematics."""
    if not classes:
        return None
    return GROUPS.get(classes[0].split(".")[0], OTHER_GROUP)


def _contributor_history(owners: Iterable[tuple[str, date]], now: datetime) -> dict[date, int]:
    """Count the accounts owning a registered repository at the end of each day."""
    first_day: dict[str, date] = {}
    for owner, day in owners:
        first_day[owner] = min(day, first_day.get(owner, day))
    if not first_day:
        return {}
    new = Counter(first_day.values())
    history, total, day = {}, 0, min(new)
    while day <= now.astimezone(UTC).date():
        total += new[day]
        history[day] = total
        day += timedelta(days=1)
    return history


def _fingerprint(entry: Mapping[str, Any]) -> str:
    """Of what the listing gives. What a project declares cannot change within a version."""
    kept = {k: entry[k] for k in ("id", "version", "status", "title", "arxiv", "msc")}
    text = json.dumps(kept, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(text.encode()).hexdigest()[:16]
