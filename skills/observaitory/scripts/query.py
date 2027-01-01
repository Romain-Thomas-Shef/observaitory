# /// script
# requires-python = ">=3.12"
# dependencies = ["polars>=2.2.0", "pyyaml>=6.0"]
# ///
"""Search the records of the observAItory, rebuilt from its official snapshots.

Reads the cache written by sync.py. Each source's state is
rebuilt as the pipeline does: snapshots applied in order, the last row of a record winning,
records excluded on request left out.

    uv run query.py erdos 548 --source lefttosolve --limit 5
    uv run query.py --id A393858             OEIS, Erdős, DOI, arXiv or a platform's own id
    uv run query.py --id ngc-3621-hsc-44261340-fade --follow-ups
    uv run query.py dark companion --source skydex --since 2026-12-20 --format table
    uv run query.py --source hexagon --ai-company Anthropic --limit 3
    uv run query.py --parent skydex:<finding>    its follow-ups
    uv run query.py --id hex:2612.04379 --entities   the matches across platforms

JSON on stdout (or --format table or csv, with the credit line at the end of the table and on
stderr for csv); errors on stderr, with exit code 1.
"""

import argparse
import csv
import io
import sys
from collections.abc import Callable, Iterable
from typing import Any

import obslib

Test = Callable[[obslib.Row], bool]
FOLLOW_UPS = 25  # follow-ups listed under a result; follow_up_count gives them all
COLUMNS = (
    "record_id", "source", "kind", "status", "published", "title", "url", "field", "subfield",
    "parent_id", "ai_models",
)  # fmt: skip


def id_test(wanted: str, entities: list[obslib.Row]) -> tuple[str | None, Test]:
    """--id: a canonical key, as the search page reads the query, which also finds every record
    of the work or problem it names; or the record's own id, or the value of one of its
    identifiers. Case does not matter."""
    key = obslib.query_identifier(wanted)
    plain = wanted.strip().lower()
    matched = obslib.entity_records(entities, key) if key else set()

    def test(record: obslib.Row) -> bool:
        if plain in (record["record_id"].lower(), record["source_id"].lower()):
            return True
        if record["record_id"] in matched:
            return True
        if key and key in {k for _, k in obslib.canonical_keys(record)}:
            return True
        return any(
            plain in (i.strip().lower(), i.partition(":")[2].strip().lower())
            for i in record["identifiers"]
        )

    return key, test


def ai_test(args: argparse.Namespace, catalogue: obslib.Catalogue) -> Test:
    def test(record: obslib.Row) -> bool:
        names = catalogue.classify(record["ai_models"] or [])["names"]
        if args.ai_company:
            names = [n for n in names if n["company"].lower() == args.ai_company.lower()]
        if args.ai_model:
            names = [n for n in names if n["name"].lower() == args.ai_model.lower()]
        if args.open_weights:
            names = [n for n in names if n["open_weights"]]
        return bool(names)

    return test


def filters(args: argparse.Namespace, catalogue: obslib.Catalogue | None) -> list[Test]:
    tests: list[Test] = []
    if args.text:
        wanted = obslib.words(" ".join(args.text))
        if not wanted:
            raise obslib.ObsError("the query has only words that are never searched ('the', …)")
        tests.append(lambda r: obslib.matches_words(obslib.record_words(r), wanted))
    if args.field:
        tests.append(lambda r: r["field"] == args.field)
    if args.category:
        tests.append(lambda r: args.category.lower() in (r["subfield"] or "").lower())
    if args.subject:
        tests.append(lambda r: any(args.subject.lower() in s.lower() for s in r["subjects"] or []))
    if args.kind != "any":
        tests.append(lambda r: r["kind"] == args.kind)
    if args.status != "all":
        tests.append(lambda r: r["status"] == args.status)
    if since := obslib.day_arg(args.since):
        tests.append(lambda r: obslib.published_day(r) >= since)
    if until := obslib.day_arg(args.until):
        tests.append(lambda r: obslib.published_day(r) <= until)
    if catalogue:
        tests.append(ai_test(args, catalogue))
    return tests


def shape(record: obslib.Row, columns: Iterable[str]) -> obslib.Row:
    out: obslib.Row = {}
    for name in columns:
        value = obslib.published_day(record) if name == "published" else record.get(name)
        out[name] = value.isoformat() if hasattr(value, "isoformat") else value
    return out


def descendants(children: dict[str, list[obslib.Row]], rid: str) -> list[obslib.Row]:
    """The follow-ups of a record, at every level, oldest first."""
    out, todo, seen = [], [rid], {rid}
    while todo:
        for child in children.get(todo.pop(), []):
            if child["record_id"] not in seen:
                seen.add(child["record_id"])
                out.append(child)
                todo.append(child["record_id"])
    return sorted(out, key=lambda r: (obslib.published_day(r), r["record_id"]))


def cell(value: Any) -> Any:  # noqa: ANN401 (any value of a record)
    """A CSV cell. One that starts like a formula gets a ', so spreadsheets do not run it."""
    if isinstance(value, list):
        value = "; ".join(map(str, value))
    if isinstance(value, str) and value[:1] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + value
    return value


def render(results: list[obslib.Row], form: str) -> str:
    if form == "csv":
        obslib.log(obslib.CREDIT)  # on stderr, so that the file holds only the table
        buffer = io.StringIO()
        if results:
            writer = csv.DictWriter(buffer, fieldnames=list(results[0]), extrasaction="ignore")
            writer.writeheader()
            writer.writerows({k: cell(v) for k, v in row.items()} for row in results)
        return buffer.getvalue()
    lines = [f"{'published':10}  {'platform':11}  {'kind':9}  {'status':9}  title"]
    for row in results:
        lines.append(
            f"{row.get('published', ''):10}  {row.get('source', ''):11}  {row.get('kind', ''):9}  "
            f"{row.get('status', ''):9}  {(row.get('title') or '')[:90]}\n"
            f"{'':46}{row.get('url', '')}"
        )
    return "\n".join([*lines, "", obslib.CREDIT]) + "\n"


def parser() -> argparse.ArgumentParser:
    count = obslib.whole_number
    p = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    p.add_argument("text", nargs="*", help="words; each starts a word of the title, category or AI")
    p.add_argument("--id", help="an identifier: record id, DOI, arXiv, OEIS, 'erdos 548', …")
    p.add_argument("--source", nargs="+", metavar="KEY", help="sources (default: enabled ones)")
    p.add_argument("--field", help="field key: mathematics, astronomy, computer_science, …")
    p.add_argument("--category", help="part of the source's own category (column subfield)")
    p.add_argument("--subject", help="part of a subject (Left to Solve)")
    p.add_argument("--kind", choices=["result", "follow_up", "any"], default="any")
    p.add_argument(
        "--status",
        choices=["active", "withdrawn", "removed", "all"],
        default="active",
        help="default: active, as the site lists",
    )
    p.add_argument("--since", help="published on this UTC day or later (YYYY-MM-DD)")
    p.add_argument("--until", help="published on this UTC day or earlier (YYYY-MM-DD)")
    p.add_argument("--ai-company", help="declares an AI of this company (ai_models.yaml)")
    p.add_argument("--ai-model", help="declares this model or tool (e.g. 'Claude Opus 5.5')")
    p.add_argument("--open-weights", action="store_true", help="declares an open-weight model")
    p.add_argument("--parent", metavar="RECORD_ID", help="the follow-ups of this record")
    p.add_argument("--follow-ups", action="store_true", help="add each result's follow-ups")
    p.add_argument("--entities", action="store_true", help="add the matches across platforms")
    p.add_argument("--sort", choices=["newest", "oldest"], default="newest")
    p.add_argument("--limit", type=count, default=20, help="default 20; 0 for all")
    p.add_argument("--offset", type=count, default=0)
    p.add_argument("--format", choices=["json", "table", "csv"], default="json")
    p.add_argument("--full", action="store_true", help="every column, and the canonical keys")
    p.add_argument("--include-disabled", action="store_true", help="also sources not shown")
    p.add_argument("--cache", help="cache folder (default: $OBSERVAITORY_CACHE)")
    return p


def main() -> int:
    p = parser()
    args = p.parse_args()
    cache = obslib.cache_dir(args.cache)
    manifest = obslib.require_cache(cache)
    known = obslib.load_sources(cache)
    if args.source:
        keys = [s.lower() for s in args.source]
    else:
        keys = obslib.enabled_sources(cache, args.include_disabled)
    if unknown := [k for k in keys if k not in known]:
        raise obslib.ObsError(f"unknown sources: {', '.join(unknown)}; known: {', '.join(known)}")
    if args.source and (missing := set(keys) - set(obslib.synced_sources(manifest))):
        raise obslib.ObsError(f"not in the cache: {', '.join(sorted(missing))}; run sync.py")

    by_ai = args.ai_company or args.ai_model or args.open_weights
    catalogue = obslib.Catalogue.load(cache) if by_ai or args.full else None
    tests = filters(args, catalogue if by_ai else None)
    entities = obslib.load_entities(cache) if args.id or args.entities else []
    key = None
    if args.id:
        key, test = id_test(args.id, entities)
        tests.append(test)

    records: dict[str, obslib.Row] = {}
    for k in keys:
        records |= obslib.load_state(cache, k, manifest)
    children: dict[str, list[obslib.Row]] = {}
    for r in records.values():
        if r["parent_id"]:
            children.setdefault(r["parent_id"], []).append(r)
    if args.parent:
        if args.parent not in records and args.parent not in children:
            raise obslib.ObsError(f"no record or follow-ups for {args.parent}")
        pool = descendants(children, args.parent)
    else:
        pool = list(records.values())
    hits = [r for r in pool if all(t(r) for t in tests)]
    hits.sort(
        key=lambda r: (r["published_at"] or r["fetched_at"], r["record_id"]),
        reverse=args.sort == "newest",
    )
    end = None if args.limit == 0 else args.offset + args.limit
    page = hits[args.offset : end]

    columns = (*obslib.schema().names(), "published") if args.full else COLUMNS
    results = [shape(r, columns) for r in page]
    registry: dict[str, list[obslib.Row]] = {}
    for e in entities:
        for rid in e["record_ids"]:
            registry.setdefault(rid, []).append(e)
    for row, r in zip(results, page, strict=True):
        if args.entities:
            row["entities"] = [
                {k: e[k] for k in ("kind", "key", "label", "first_record_id", "record_ids")}
                for e in registry.get(r["record_id"], [])
            ]
        if args.full and catalogue:
            row["canonical_keys"] = sorted(k for _, k in obslib.canonical_keys(r))
            found = catalogue.classify(r["ai_models"] or [])["names"]
            row["ai_declared"] = [f"{n['name']} ({n['company']}, {n['kind']})" for n in found]
        if args.follow_ups:
            follow = [
                f
                for f in descendants(children, r["record_id"])
                if args.status in ("all", f["status"])
            ]
            row["follow_up_count"] = len(follow)
            row["follow_ups"] = [
                shape(f, ("record_id", "published", "status", "title", "url"))
                for f in follow[:FOLLOW_UPS]
            ]
    if args.format != "json":
        sys.stdout.write(render(results, args.format))
        return 0
    asked = {
        k: v for k, v in vars(args).items() if v not in (p.get_default(k), []) and k != "cache"
    }
    obslib.emit(
        {
            "status": "success",
            "query": asked,
            "identifier_key": key,
            "platforms": keys,
            "data": {"commit": manifest.get("commit"), "synced_at": manifest.get("synced_at")},
            "total": len(hits),
            "returned": len(results),
            "offset": args.offset,
            "results": results,
            "credit": obslib.CREDIT,
        }
    )
    return 0


if __name__ == "__main__":
    obslib.run_main(main)
