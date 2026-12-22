"""Skydex: astronomical findings kept as Markdown files on GitHub.

What is counted, and why, is in docs/sources/skydex.md.
"""

import csv
import json
import math
import re
import subprocess
from collections import Counter
from collections.abc import Iterable, Iterator, Mapping
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime, timedelta
from typing import Any

import httpx
import yaml

from pipeline import ai_models
from pipeline.config import Source
from pipeline.github import Repository
from pipeline.http import get
from pipeline.records import Record
from pipeline.sources.base import Listing, RawRecord

FINDINGS = "findings"
FOLLOW_UPS = "findings/followups"
TIMESTAMPS = "findings/_timestamps.json"
# Folders of code and data tables, one per finding that has one.
CODE = "findings/code"
# The tables of a batch that may list its objects, in order of preference.
TABLES = tuple(
    f"{name}.{ext}" for name in ("catalog", "positions") for ext in ("csv", "psv", "tsv")
)
DOWNLOADS_AT_ONCE = 6
# The lines that credit the people and the AI behind a finding.
CREDITS = ("discoverer", "found_by", "measured_by")
# What we read from each file: "ai1" added the declared AI, "ai2" the trailers of its commit,
# "ai3" its Agent-Model, Agent-Platform and Authored-by trailers, "ai3-t" the page's heading as
# the title.
# "pos" the position of the object and the table of a batch's objects, "pos2" identifiers without
# links to accounts.
READ = "ai3-t-pos2"
# The five areas Skydex sorts every listed finding into, by address of their page.
TOPICS = {
    "stars": "Stars and transients",
    "compact": "Compact objects",
    "solar-system": "Solar System",
    "extragalactic": "Extragalactic",
    "exoplanets": "Exoplanets",
}


def fetch(
    source: Source, known: Mapping[str, str | None], client: httpx.Client, now: datetime
) -> Listing:
    """List every finding and follow-up, and download the new and changed ones."""
    repository = Repository(client, source.settings["repo"])
    files = {
        name.removesuffix(".md"): sha
        for name, sha in repository.files(FINDINGS).items()
        if name.endswith(".md") and not name.startswith("_")
    }
    for path, sha in repository.files(FOLLOW_UPS, recursive=True).items():
        # Follow-ups are <finding>/<id>.md. Deeper Markdown files belong to their code.
        if path.endswith(".md") and path.count("/") == 1 and "/_" not in path:
            files[path.removesuffix(".md")] = sha

    topics = _topics(source, client, files)
    # A finding's code folder may hold the table of its objects: its hash tells when it changes.
    code = repository.folders(CODE)
    # The area is not in the file, so it is part of the fingerprint: if it changes, we notice.
    # The version of what we read from a file ends it, so reading more re-reads every file once.
    fingerprints = {
        key: f"{sha}:{topics.get(key, '')}:{READ}" + (f":{code[key]}" if key in code else "")
        for key, sha in files.items()
    }

    timestamps = json.loads(repository.read(TIMESTAMPS))
    published = {
        key: datetime.fromisoformat(entry["at"])
        for group in ("findings", "followups")
        for key, entry in timestamps[group].items()
    }

    listed: dict[str, str | None] = {}
    wanted: list[str] = []
    warnings: list[str] = []
    trailers: dict[str, str] = {}
    for source_id, fingerprint in sorted(fingerprints.items()):
        record_id = f"{source.key}:{source_id}"
        if source_id in published:
            listed[record_id] = fingerprint
            if known.get(record_id) != fingerprint:
                wanted.append(source_id)
            continue
        # Skydex writes the timestamp just after publishing, so the next run will have it.
        warnings.append(f"{source_id}: no publication time yet, left for the next run")
        if record_id in known:
            listed[record_id] = known[record_id]

    if wanted:
        try:
            trailers = repository.added_by(FINDINGS)
        except (OSError, subprocess.SubprocessError) as error:
            warnings.append(f"commits could not be read, so only credit lines name the AI: {error}")

    def download(source_id: str) -> RawRecord:
        path = _path(source_id)
        text = repository.read(path)
        header = _header(text)
        withdrawn = _is_withdrawn(header)
        table = None
        if source_id in code and _batch(header):
            names = repository.files(f"{CODE}/{source_id}")
            if name := next((t for t in TABLES if t in names), None):
                table = (name, repository.read(f"{CODE}/{source_id}/{name}"))
        return RawRecord(
            source_id=source_id,
            text=text,
            table=table,
            fingerprint=fingerprints[source_id],
            published_at=published[source_id],
            fetched_at=now,
            withdrawn_at=_withdrawal_date(repository, path) if withdrawn else None,
            subfield=topics.get(source_id),
            ai_lines=trailers.get(path, ""),
        )

    with ThreadPoolExecutor(DOWNLOADS_AT_ONCE) as pool:
        changed = list(pool.map(download, wanted))
    warnings += [
        f"{raw.source_id}: the header is malformed, read as far as possible"
        for raw in changed
        if not _read_header(raw.text)[1]
    ]
    credits: dict[str, tuple[str, ...]] = {}
    try:
        texts = repository.texts(FINDINGS, FOLLOW_UPS)
    except (OSError, subprocess.SubprocessError) as error:
        warnings.append(f"files could not be read, so returning submitters stay as before: {error}")
    else:
        credits = {
            f"{source.key}:{source_id}": accounts
            for source_id in files
            if (accounts := _accounts(_header(texts.get(_path(source_id), ""))))
        }
    contributors = _count_contributors(source, client)
    if contributors is None:
        warnings.append("the authors page has changed, so contributors were not counted")
    return Listing(
        listed=listed,
        changed=changed,
        contributors=contributors,
        # Only a first run reads every file, which is what the past needs.
        contributor_history={} if known else _contributor_history(changed, now),
        credits=credits,
        warnings=warnings,
    )


def to_records(source: Source, raw: RawRecord) -> Iterator[Record]:
    """Turn one file into a record. Names and labels in the file are left behind."""
    header = _header(raw.text)
    finding, _, follow_up = raw.source_id.partition("/")
    batch = _batch(header)
    yield Record(
        record_id=f"{source.key}:{raw.source_id}",
        source=source.key,
        source_id=raw.source_id,
        url=f"{source.homepage}/{finding}" + (f"#followup-{follow_up}" if follow_up else ""),
        title=_title(header) or raw.source_id,
        field=source.field,
        subfield=raw.subfield,
        kind="follow_up" if follow_up else "result",
        parent_id=f"{source.key}:{finding}" if follow_up else None,
        batch_size=batch,
        identifiers=_identifiers(header.get("identifiers")),
        position=_position(header.get("coords")),
        objects=_objects(raw.table, batch),
        ai_models=_declared_ai(header, raw.ai_lines),
        published_at=raw.published_at,
        fetched_at=raw.fetched_at,
        fingerprint=raw.fingerprint,
        status="withdrawn" if raw.withdrawn_at else "active",
        withdrawn_at=raw.withdrawn_at,
    )


def _topics(source: Source, client: httpx.Client, files: Mapping[str, str]) -> dict[str, str]:
    """Return the area of each finding.

    Read from the site's pages, because the area is neither in the files nor in an API.
    """
    topics: dict[str, str] = {}
    for address, name in TOPICS.items():
        page = get(client, f"{source.homepage}/t/{address}").text
        for link in re.findall(r'href="/([^"/]+)"', page):
            if link in files:
                topics[link] = name
    findings = sum("/" not in key for key in files)
    # Skydex leaves out withdrawn findings. Many more missing means that the pages have changed.
    if len(topics) < 0.9 * findings:
        raise RuntimeError(f"only {len(topics)} of {findings} findings are on the topic pages")
    return topics


def _count_contributors(source: Source, client: httpx.Client) -> int | None:
    """Count the entries of the authors page. Only the number leaves this function."""
    page = get(client, f"{source.homepage}/u").text
    return len({link.lower() for link in re.findall(r'href="/u/([^"/]+)"', page)}) or None


def _path(source_id: str) -> str:
    return f"{FOLLOW_UPS if '/' in source_id else FINDINGS}/{source_id}.md"


def _accounts(header: Mapping[str, Any]) -> tuple[str, ...]:
    """The accounts a file credits, each once. Only used to count them; they are never stored."""
    credit = " ".join(str(header.get(key) or "") for key in ("discoverer", "github", "author"))
    return tuple(dict.fromkeys(re.findall(r"@([\w-]+)", credit.lower())))


def _contributor_history(files: Iterable[RawRecord], now: datetime) -> dict[date, int]:
    """Count the accounts credited up to the end of each day. Only the numbers are returned."""
    first_day: dict[str, date] = {}
    for raw in files:
        day = raw.published_at.astimezone(UTC).date()
        for account in _accounts(_header(raw.text)):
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


_CLOSED = re.compile(r"---\s*\n(.*?)\n---\s*(?:\n|$)", re.DOTALL)
_OPEN = re.compile(r"---\s*\n(.*?)\n#", re.DOTALL)
_NEXT_FIELD = re.compile(r"\n(?=\w+:)")


def _read_header(text: str) -> tuple[dict[str, Any], bool]:
    """Return the YAML header, and whether it was well formed.

    Some files have the closing line stuck to the end of another one. The header then ends at the
    first heading, and is read field by field, leaving out the fields that cannot be read.
    """
    closed = _CLOSED.match(text)
    match = closed or _OPEN.match(text)
    if match is None:
        return {}, False
    try:
        header = yaml.load(match[1], Loader=yaml.CSafeLoader)
        if isinstance(header, dict):
            return header, closed is not None
    except yaml.YAMLError:
        pass
    fields: dict[str, Any] = {}
    for part in _NEXT_FIELD.split(match[1]):
        try:
            field = yaml.load(part, Loader=yaml.CSafeLoader)
        except yaml.YAMLError:
            continue
        if isinstance(field, dict):
            fields |= field
    return fields, False


def _header(text: str) -> dict[str, Any]:
    return _read_header(text)[0]


def _is_withdrawn(header: dict[str, Any]) -> bool:
    return header.get("withdrawn") is True or header.get("status") == "withdrawn"


def _withdrawal_date(repository: Repository, path: str) -> datetime:
    """Return the date of the oldest commit since which the file has been withdrawn."""
    commits = repository.history(path)
    withdrawn_at = commits[0][1]
    for commit, committed_at in commits[1:]:
        if not _is_withdrawn(_header(repository.read(path, commit))):
            break
        withdrawn_at = committed_at
    return withdrawn_at


def _declared_ai(header: dict[str, Any], trailers: str = "") -> list[str]:
    """The models and tools named in the credit lines and in the trailers of the commit that added
    the file; only their names are kept (spec.md §7.1)."""
    lines = [str(v) for v in _values(header, CREDITS) if v] + [trailers]
    lines = [line for line in lines if line]
    return ai_models.find_in_text(ai_models.default(), "\n".join(lines)) if lines else []


def _values(value: object, keys: tuple[str, ...]) -> Iterator[object]:
    """The values of these keys anywhere in the header."""
    if isinstance(value, dict):
        for key, inner in value.items():
            if key in keys and not isinstance(inner, dict | list):
                yield inner
            else:
                yield from _values(inner, keys)
    elif isinstance(value, list):
        for inner in value:
            yield from _values(inner, keys)


# A status that Skydex puts before the heading of a withdrawn finding: a label, never stored.
_STATUS = re.compile(r"^(?:withdrawn|retracted|superseded)\b[^:]{0,40}:\s*", re.I)


def _title(header: dict[str, Any]) -> str | None:
    """The heading of the finding's page: `short_description`, which Skydex shows as the title,
    above `name` (often only the object, such as "TYC 9155-1507-1") and `title`."""
    for key in ("short_description", "name", "title"):
        if text := _STATUS.sub("", " ".join(str(header.get(key) or "").split())):
            return text
    return None


# A link to someone's account or repository, and a note in brackets that holds one.
_ACCOUNT = r"(?:github\.com|gitlab\.com|skydex\.org/u)/"
_ACCOUNT_LINK = re.compile(_ACCOUNT, re.I)
_ACCOUNT_NOTE = re.compile(
    rf"\s*(?:\([^()]*{_ACCOUNT}[^()]*\)|\[[^\[\]]*{_ACCOUNT}[^\[\]]*\])", re.I
)


def _identifiers(value: object) -> list[str]:
    """Return the identifiers the source gives, as a list or a mapping of catalogue to id, as
    written but without links to accounts, which name people and no object (spec.md §5.1)."""
    cleaned = (_ACCOUNT_NOTE.sub("", text).strip() for text in _written(value))
    return list(dict.fromkeys(i for i in cleaned if i and not _ACCOUNT_LINK.search(i)))


def _written(value: object) -> list[str]:
    if isinstance(value, dict):
        return [f"{key}: {entry}" for key, entry in value.items() if entry]
    if isinstance(value, list):
        found = [i for entry in value for i in (_written(entry) or [str(entry)]) if entry]
        return found
    return []


def _batch(header: dict[str, Any]) -> int | None:
    batch = header.get("batch_count")
    return batch if type(batch) is int else None


def _degrees(ra: object, dec: object) -> list[float] | None:
    """ICRS degrees, if both are numbers in range."""
    try:
        ra, dec = float(str(ra)), float(str(dec))
    except ValueError:
        return None
    if not (math.isfinite(ra) and math.isfinite(dec)) or not (0 <= ra < 360 and -90 <= dec <= 90):
        return None
    return [ra, dec]


def _position(coords: object) -> list[float] | None:
    """The `coords` of a finding: `ra_deg` and `dec_deg`, or `ra` and `dec`, in degrees."""
    if not isinstance(coords, dict):
        return None
    for ra, dec in (("ra_deg", "dec_deg"), ("ra", "dec")):
        if coords.get(ra) is not None and coords.get(dec) is not None:
            return _degrees(coords[ra], coords[dec])
    return None


_RA = re.compile(r"^ra(.*)$", re.I)


def _objects(table: tuple[str, str] | None, batch: int | None) -> list[list[float]]:
    """The positions in a batch's table: the first pair of columns `ra…` and `dec…` (or `de…`)
    with the same ending, read as degrees. A table with more rows than the batch lists the
    searched sample rather than the result, so it gives nothing (spec.md §5.1)."""
    if table is None or batch is None:
        return []
    name, text = table
    delimiter = {"psv": "|", "tsv": "\t"}.get(name.rsplit(".", 1)[-1], ",")
    lines = [line for line in text.splitlines() if line.strip() and not line.startswith("#")]
    rows = list(csv.reader(lines, delimiter=delimiter))
    if not rows:
        return []
    columns = [column.strip().lower() for column in rows[0]]
    pair = next(
        (
            (i, columns.index(prefix + m[1]))
            for i, column in enumerate(columns)
            if (m := _RA.match(column))
            for prefix in ("dec", "de")
            if prefix + m[1] in columns
        ),
        None,
    )
    if pair is None or len(rows) - 1 > batch:
        return []
    ra, dec = pair
    return [
        position
        for row in rows[1:]
        if len(row) > max(ra, dec) and (position := _degrees(row[ra], row[dec]))
    ]
