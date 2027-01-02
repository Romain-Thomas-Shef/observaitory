"""Earthdex: findings about the Earth kept as Markdown files on GitHub, in the format of Skydex.

What is counted, and why, is in docs/sources/earthdex.md. Pastdex, which was split from Earthdex,
is read by the same code with its own topics (pastdex.py).
"""

import json
import subprocess
from collections.abc import Collection, Iterator, Mapping
from datetime import datetime

import httpx

from pipeline.config import Source
from pipeline.github import Repository
from pipeline.records import Record
from pipeline.sources import skydex
from pipeline.sources.base import Listing, RawRecord

# What we read from each file; a new version reads every file again.
READ = "2"
# The six topics each finding chooses from, and our field for it where it is not Earth science.
TOPICS = {
    "geology": None,
    "hydrology": None,
    "atmosphere": None,
    "environment": None,
    "biology": "biology",
    "archaeology": "archaeology",
}


def fetch(
    source: Source,
    known: Mapping[str, str | None],
    client: httpx.Client,
    now: datetime,
    *,
    topics: Mapping[str, str | None] = TOPICS,
) -> Listing:
    """List every finding and follow-up. All are read each day, from one small clone."""
    repository = Repository(client, source.settings["repo"])
    files = {
        name.removesuffix(".md"): sha
        for name, sha in repository.files(skydex.FINDINGS).items()
        if name.endswith(".md") and not name.startswith("_")
    }
    for path, sha in repository.files(skydex.FOLLOW_UPS, recursive=True).items():
        # Follow-ups are <finding>/<id>.md. Deeper Markdown files belong to their code.
        if path.endswith(".md") and path.count("/") == 1 and "/_" not in path:
            files[path.removesuffix(".md")] = sha
    texts = repository.texts(f"/{skydex.FINDINGS}/*.md", f"/{skydex.FOLLOW_UPS}/*/*.md")
    headers = {key: skydex._header(texts[skydex._path(key)]) for key in files}
    timestamps = json.loads(repository.read(skydex.TIMESTAMPS))
    published = {
        key: datetime.fromisoformat(entry["at"])
        for group in ("findings", "followups")
        for key, entry in timestamps[group].items()
    }

    listed: dict[str, str | None] = {}
    wanted: list[str] = []
    warnings: list[str] = []
    for source_id, sha in sorted(files.items()):
        record_id = f"{source.key}:{source_id}"
        if source_id not in published:
            # The timestamp is written just after publishing, so the next run will have it.
            warnings.append(f"{source_id}: no publication time yet, left for the next run")
            if record_id in known:
                listed[record_id] = known[record_id]
            continue
        listed[record_id] = f"{sha}:{READ}"
        if known.get(record_id) != listed[record_id]:
            wanted.append(source_id)
            topic = headers[source_id].get("topic")
            if "/" not in source_id and topic not in topics:
                warnings.append(f"{source_id}: unknown topic {topic!r}, stored without an area")

    trailers: dict[str, str] = {}
    if wanted:
        try:
            trailers = repository.added_by(skydex.FINDINGS)
        except (OSError, subprocess.SubprocessError) as error:
            warnings.append(f"commits could not be read, so only credit lines name the AI: {error}")

    changed = []
    for source_id in wanted:
        path = skydex._path(source_id)
        withdrawn = skydex._is_withdrawn(headers[source_id])
        changed.append(
            RawRecord(
                source_id=source_id,
                text=texts[path],
                fingerprint=f"{files[source_id]}:{READ}",
                published_at=published[source_id],
                fetched_at=now,
                withdrawn_at=skydex._withdrawal_date(repository, path) if withdrawn else None,
                ai_lines=trailers.get(path, ""),
            )
        )
        if not skydex._read_header(texts[path])[1]:
            warnings.append(f"{source_id}: the header is malformed, read as far as possible")
    credits = {
        f"{source.key}:{source_id}": accounts
        for source_id, header in headers.items()
        if (accounts := skydex._accounts(header))
    }
    return Listing(
        listed=listed,
        changed=changed,
        # The same number as on the site's page of contributors, /u.
        contributors=len({a for accounts in credits.values() for a in accounts}) or None,
        # Only a first run has every file in `changed`, which is what the past needs.
        contributor_history={} if known else skydex._contributor_history(changed, now),
        credits=credits,
        warnings=warnings,
    )


def to_records(
    source: Source,
    raw: RawRecord,
    *,
    topics: Mapping[str, str | None] = TOPICS,
    open_places: Collection[str] = ("public",),
) -> Iterator[Record]:
    """Turn one file into a record. Names, labels and places in the file are left behind."""
    header = skydex._header(raw.text)
    finding, _, follow_up = raw.source_id.partition("/")
    topic = header.get("topic") if header.get("topic") in topics and not follow_up else None
    # Some places are withheld to protect them. Coordinates are never stored, and identifiers,
    # which could name the place, only when the finding says that it has nothing to protect.
    shown = header.get("location") in open_places
    yield Record(
        record_id=f"{source.key}:{raw.source_id}",
        source=source.key,
        source_id=raw.source_id,
        url=f"{source.homepage}/{finding}" + (f"#followup-{follow_up}" if follow_up else ""),
        title=skydex._title(header) or raw.source_id,
        field=topics.get(topic) or source.field,
        subfield=topic.capitalize() if topic else None,
        kind="follow_up" if follow_up else "result",
        parent_id=f"{source.key}:{finding}" if follow_up else None,
        batch_size=skydex._batch(header),
        identifiers=skydex._identifiers(header.get("identifiers")) if shown else [],
        ai_models=skydex._declared_ai(header, raw.ai_lines),
        published_at=raw.published_at,
        fetched_at=raw.fetched_at,
        fingerprint=raw.fingerprint,
        status="withdrawn" if raw.withdrawn_at else "active",
        withdrawn_at=raw.withdrawn_at,
    )
