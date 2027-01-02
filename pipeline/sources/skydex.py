"""Skydex: astronomical findings kept as Markdown files on GitHub.

What is counted, and why, is in docs/sources/skydex.md.
"""

import json
import re
import subprocess
from collections import Counter
from collections.abc import Iterable, Iterator, Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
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
from pipeline.sources.skydex_tables import EXTENSIONS, NAMED, SMALLEST, degrees, read_list

FINDINGS = "findings"
FOLLOW_UPS = "findings/followups"
TIMESTAMPS = "findings/_timestamps.json"
# Folders of code and data tables, one per finding that has one.
CODE = "findings/code"
DOWNLOADS_AT_ONCE = 6
# The lines that credit the people and the AI behind a finding.
CREDITS = ("discoverer", "found_by", "measured_by")
# What we read from each file: "ai1" added the declared AI, "ai2" the trailers of its commit,
# "ai3" its Agent-Model, Agent-Platform and Authored-by trailers, "ai4" the same with the models of
# 21 December 2026 in the list (Claude Opus 5.6 and Sonnet 5.6), "-t" the page's heading as
# the title.
# "pos" the position of the object and the table of a batch's objects, "pos2" identifiers without
# links to accounts.
READ = "ai4-t-pos2"
# What we read from the tables of a batch. It ends the fingerprint of batches only, so reading more
# from tables re-reads the batches and no other finding. "names1" added tables of any name, and
# the names of the objects; "names2" Gaia numbers in columns such as "dr4_source_id".
READ_TABLES = "names2"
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
    warnings: list[str] = []
    try:
        texts = repository.texts(f"/{FINDINGS}/*.md", f"/{FOLLOW_UPS}/*/*.md")
    except (OSError, subprocess.SubprocessError) as error:
        texts = {}
        warnings.append(f"files could not be read, so returning submitters stay as before: {error}")
    headers = {key: _header(texts[path]) for key in files if (path := _path(key)) in texts}

    def fingerprint(key: str) -> str:
        # The area is not in the file, so it is part of the fingerprint: if it changes, we notice.
        # The version of what we read from a file follows, so reading more re-reads every file.
        plain = f"{files[key]}:{topics.get(key, '')}:{READ}"
        if key not in code:
            return plain
        plain += f":{code[key]}"
        with_tables = f"{plain}:{READ_TABLES}"
        if key in headers:
            return with_tables if _lists_objects(headers[key]) else plain
        # The file could not be read this time: what we hold is still right if nothing changed.
        return with_tables if known.get(f"{source.key}:{key}") == with_tables else plain

    fingerprints = {key: fingerprint(key) for key in files}

    timestamps = json.loads(repository.read(TIMESTAMPS))
    published = {
        key: datetime.fromisoformat(entry["at"])
        for group in ("findings", "followups")
        for key, entry in timestamps[group].items()
    }

    listed: dict[str, str | None] = {}
    wanted: list[str] = []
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
        text = texts[path] if path in texts else repository.read(path)
        withdrawn = _is_withdrawn(_header(text))
        return RawRecord(
            source_id=source_id,
            text=text,
            fingerprint=fingerprints[source_id],
            published_at=published[source_id],
            fetched_at=now,
            withdrawn_at=_withdrawal_date(repository, path) if withdrawn else None,
            subfield=topics.get(source_id),
            ai_lines=trailers.get(path, ""),
        )

    with ThreadPoolExecutor(DOWNLOADS_AT_ONCE) as pool:
        changed = list(pool.map(download, wanted))
    batches = {
        raw.source_id: header
        for raw in changed
        if raw.source_id in code and _lists_objects(header := _header(raw.text))
    }
    try:
        tables = _tables(repository, batches)
    except (OSError, subprocess.SubprocessError) as error:
        # Stored without their tables, they would lose their lists: the next run reads them.
        warnings.append(
            f"tables could not be read, so {len(batches)} batches wait for the next run: {error}"
        )
        changed = [raw for raw in changed if raw.source_id not in batches]
        for source_id in batches:
            record_id = f"{source.key}:{source_id}"
            if record_id in known:
                listed[record_id] = known[record_id]
            else:
                del listed[record_id]
    else:
        changed = [replace(raw, tables=tables.get(raw.source_id, {})) for raw in changed]
    warnings += [
        f"{raw.source_id}: the header is malformed, read as far as possible"
        for raw in changed
        if not _read_header(raw.text)[1]
    ]
    credits = {
        f"{source.key}:{source_id}": accounts
        for source_id, header in headers.items()
        if (accounts := _accounts(header))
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
    objects, names = [], []
    if _lists_objects(header):
        objects, names = read_list(raw.tables, _batch(header), header)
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
        batch_size=_batch(header),
        identifiers=_identifiers(header.get("identifiers")),
        position=_position(header.get("coords")),
        objects=objects,
        object_names=names,
        ai_models=_declared_ai(header, raw.ai_lines),
        published_at=raw.published_at,
        fetched_at=raw.fetched_at,
        fingerprint=raw.fingerprint,
        status="withdrawn" if raw.withdrawn_at else "active",
        withdrawn_at=raw.withdrawn_at,
    )


def _tables(
    repository: Repository, batches: Mapping[str, Mapping[str, Any]]
) -> dict[str, dict[str, str]]:
    """The tables of these findings that may list their objects, by finding and file name.

    First those with the usual names. The others only for a batch whose list is not in them, and
    that is large enough for a table of another name to be read (spec.md §5.1)."""
    found: dict[str, dict[str, str]] = {}

    def read(source_ids: Iterable[str], names: Sequence[str]) -> None:
        folders = [f"/{CODE}/{re.sub(r'([\\*?[])', r'\\\1', key)}" for key in source_ids]
        if not folders:
            return
        for path, text in repository.texts(*(f"{f}/{n}" for f in folders for n in names)).items():
            key, _, name = path.removeprefix(f"{CODE}/").partition("/")
            found.setdefault(key, {})[name] = text

    read(batches, NAMED)
    read(
        [
            key
            for key, header in batches.items()
            if (_batch(header) or 0) >= SMALLEST
            and not read_list(found.get(key, {}), _batch(header), header)[0]
        ],
        [f"*.{extension}" for extension in EXTENSIONS],
    )
    return found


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
    """The accounts a file credits, each once. Only used to count them; they are never stored.

    A handle with an underscore is from another site, as GitHub's have none."""
    credit = " ".join(str(header.get(key) or "") for key in ("discoverer", "github", "author"))
    handles = re.findall(r"@([\w-]+)", credit.lower())
    return tuple(dict.fromkeys(h for h in handles if "_" not in h))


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
_ACCOUNT = r"(?:github\.com|gitlab\.com|(?:skydex|earthdex|pastdex)\.org/u)/"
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


def _batch(header: Mapping[str, Any]) -> int | None:
    batch = header.get("batch_count")
    return batch if type(batch) is int else None


# How a finding that found nothing starts its `claim_type`.
_NULL = re.compile(r"\s*null[\s_-]*results?\b", re.I)


def _lists_objects(header: Mapping[str, Any]) -> bool:
    """Whether the tables of a finding can list its objects: it is a batch, and not a null result,
    whose objects were searched and not found (spec.md §5.1)."""
    return bool(_batch(header)) and not _NULL.match(str(header.get("claim_type") or ""))


def _position(coords: object) -> list[float] | None:
    """The `coords` of a finding: `ra_deg` and `dec_deg`, or `ra` and `dec`, in degrees."""
    if not isinstance(coords, dict):
        return None
    for ra, dec in (("ra_deg", "dec_deg"), ("ra", "dec")):
        if coords.get(ra) is not None and coords.get(dec) is not None:
            return degrees(coords[ra], coords[dec])
    return None
