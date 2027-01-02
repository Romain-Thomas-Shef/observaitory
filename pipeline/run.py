"""Command line entry point: `python -m pipeline.run --all` or `--source <key>`."""

import argparse
import json
import sys
from collections.abc import Mapping, Sequence
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import httpx

from pipeline.activity import summarise
from pipeline.build import build
from pipeline.config import SOURCES_FILE, ConfigError, Source, load_sources
from pipeline.http import new_client
from pipeline.sources import (
    aixiv,
    askully,
    clawrxiv,
    clawxiv,
    earthdex,
    hexagon,
    lefttosolve,
    openaimath,
    palomar,
    pastdex,
    proofxiv,
    skydex,
    whataifound,
)
from pipeline.sources.base import Adapter, Listing
from pipeline.store import (
    State,
    excluded,
    find_changes,
    known_fingerprints,
    load_state,
    load_stored,
    save_activity,
    save_contributors,
    save_run,
    write_snapshot,
)

REPOSITORY = SOURCES_FILE.parent
ADAPTERS: dict[str, Adapter] = {
    "aixiv": aixiv,
    "askully": askully,
    "clawrxiv": clawrxiv,
    "clawxiv": clawxiv,
    "earthdex": earthdex,
    "hexagon": hexagon,
    "lefttosolve": lefttosolve,
    "openaimath": openaimath,
    "palomar": palomar,
    "pastdex": pastdex,
    "proofxiv": proofxiv,
    "skydex": skydex,
    "whataifound": whataifound,
}


def contributions(root: Path, key: str) -> int:
    """The number of contributions in a source's total now: results and follow-ups (spec §5.1)."""
    return sum(
        r.kind in ("result", "follow_up") and r.status == "active"
        for r in load_state(root, key).values()
    )


def posted(listing: Listing, state: State) -> list[tuple[str, date]]:
    """Every (account, day) of the contributions we hold, for the totals of spec.md §7.2 only."""
    return [
        (account, (record.published_at or record.fetched_at).astimezone(UTC).date())
        for record_id, accounts in listing.credits.items()
        if (record := state.get(record_id)) and record.kind in ("result", "follow_up")
        for account in accounts
    ]


def update(
    source: Source,
    adapter: Adapter,
    root: Path,
    client: httpx.Client,
    now: datetime,
    local: bool = False,
) -> tuple[int, list[str]]:
    """Fetch what changed at one source and store it. Returns the number of records changed and
    the adapter's warnings."""
    state = load_stored(root, source.key)
    out = excluded(root)
    listing = adapter.fetch(source, known_fingerprints(state), client, now)
    records = [record for raw in listing.changed for record in adapter.to_records(source, raw)]
    # What was excluded on request is never stored again, whatever happens to it at the source.
    changes = [
        r for r in find_changes(state, listing.listed, records, now) if r.record_id not in out
    ]

    state |= {record.record_id: record for record in changes}
    state = {key: record for key, record in state.items() if key not in out}
    listed = {key: version for key, version in listing.listed.items() if key not in out}
    if known_fingerprints(state) != listed:
        raise RuntimeError("the stored records do not match the list at the source")
    path = write_snapshot(root, source.key, changes, now)
    save_contributors(
        root,
        source.key,
        listing.contributors,
        listing.contributor_history,
        now,
        listing.authors_listed,
    )
    until = now.astimezone(UTC).date() - timedelta(days=1)
    if totals := summarise(posted(listing, state), until):
        save_activity(root, source.key, totals, now)
    save_run(root, source.key, now)

    for warning in listing.warnings:
        print(f"warning: {source.key}: {warning}", file=sys.stderr)
    if listing.unknown_ai:
        # Only a local run, whose folder git ignores, lists them: they can name people.
        note = f"{len(listing.unknown_ai)} declared AI names are not in ai_models.yaml"
        if local:
            names = root / "ai-names-unknown" / f"{source.key}.json"
            names.parent.mkdir(parents=True, exist_ok=True)
            ranked = sorted(listing.unknown_ai.items(), key=lambda item: -item[1])
            names.write_text(json.dumps(dict(ranked), indent=1, ensure_ascii=False) + "\n")
            note += f"; listed in {names}"
        print(f"note: {source.key}: {note}", file=sys.stderr)
    results = [r for r in state.values() if r.kind == "result"]
    active = sum(r.status == "active" for r in results)
    follow_ups = sum(r.kind == "follow_up" and r.status == "active" for r in state.values())
    print(
        f"{source.name}: {active} results, {len(results) - active} withdrawn or removed, "
        f"{follow_ups} follow-ups. {len(changes)} records changed"
        + (f", saved in {path}." if path else ".")
    )
    return len(changes), listing.warnings


def main(
    argv: Sequence[str] | None = None,
    sources_file: Path = SOURCES_FILE,
    repository: Path = REPOSITORY,
    adapters: Mapping[str, Adapter] = ADAPTERS,
) -> int:
    """Run the pipeline and return a process exit code."""
    parser = argparse.ArgumentParser(prog="pipeline.run", description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--all", action="store_true", help="run every enabled source")
    group.add_argument("--source", metavar="KEY", help="run one source from sources.yaml")
    parser.add_argument(
        "--local",
        action="store_true",
        help="test run: write to local-data/, which git ignores, instead of data/",
    )
    parser.add_argument(
        "--summary",
        metavar="PATH",
        type=Path,
        help="also write each source's contributions before and after, error and warnings, as JSON",
    )
    args = parser.parse_args(argv)

    try:
        sources = load_sources(sources_file)
    except ConfigError as error:
        print(f"error: {error}", file=sys.stderr)
        return 2

    if args.source is not None and args.source not in sources:
        print(f"error: unknown source '{args.source}'", file=sys.stderr)
        return 2

    if args.source is not None:
        selected = [sources[args.source]]
    else:
        selected = [source for source in sources.values() if source.enabled]

    if not selected:
        print("No enabled sources; nothing to do.")
        return 0

    root = repository / ("local-data" if args.local else "data")
    now = datetime.now(UTC).replace(microsecond=0)
    failed = False
    summary: dict[str, dict[str, object]] = {}
    with new_client() as client:
        for source in selected:
            before = contributions(root, source.key)
            entry: dict[str, object] = {
                "name": source.name,
                "before": before,
                "error": None,
                "warnings": [],
            }
            # One failing source must not stop the others, but the run still reports it.
            try:
                if source.adapter not in adapters:
                    raise RuntimeError(f"no adapter '{source.adapter}' yet")
                entry["changed"], entry["warnings"] = update(
                    source, adapters[source.adapter], root, client, now, args.local
                )
            except Exception as error:
                print(f"error: {source.key}: {error}", file=sys.stderr)
                entry |= {"error": str(error) or type(error).__name__, "changed": 0}
                failed = True
            summary[source.key] = entry | {"after": contributions(root, source.key)}
    build(root, sources)
    if args.summary is not None:
        args.summary.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
