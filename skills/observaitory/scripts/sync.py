# /// script
# requires-python = ">=3.12"
# dependencies = []
# ///
"""Download the official snapshots of the observAItory into a local cache.

Every source is read at once, so that all the files are of one commit. Snapshots are never
edited, so a file already held (same git hash) is never fetched again. Two requests to the
GitHub API per run (GH_TOKEN is used if set, and never printed); the files come from
raw.githubusercontent.com, and those under data/ are checked against their git hash.

    uv run sync.py               the snapshots, runs, overrides and matches, into the cache
    uv run sync.py --extras      also the number of submitters of each source
    uv run sync.py --status      what the cache holds, without the network
    uv run sync.py --dry-run     what would be downloaded

JSON on stdout; errors on stderr, with exit code 1.
"""

import argparse
from pathlib import Path

import obslib


def status(cache: Path) -> obslib.Row:
    manifest = obslib.load_manifest(cache)
    sources: dict[str, obslib.Row] = {}
    for path, held in manifest["files"].items():
        if not (parsed := obslib.parse_snapshot(path)):
            continue
        day, key, _ = parsed
        entry = sources.setdefault(key, {"files": 0, "bytes": 0, "first": day, "last": day})
        entry["files"] += 1
        entry["bytes"] += held.get("size", 0)
        entry["first"], entry["last"] = min(entry["first"], day), max(entry["last"], day)
    return {
        "status": "success",
        "cache": str(cache),
        "commit": manifest.get("commit"),
        "synced_at": manifest.get("synced_at"),
        "sources": dict(sorted(sources.items())),
        "cache_bytes": obslib.cache_size(cache),
        "credit": obslib.CREDIT,
    }


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--cache", help="cache folder (default: $OBSERVAITORY_CACHE)")
    parser.add_argument("--ref", default="main", help="branch, tag or commit (default: main)")
    parser.add_argument("--extras", action="store_true", help="also data/contributors")
    parser.add_argument("--dry-run", action="store_true", help="say what would be downloaded")
    parser.add_argument("--status", action="store_true", help="what the cache holds; no network")
    args = parser.parse_args()
    cache = obslib.cache_dir(args.cache)
    if args.status:
        obslib.emit(status(cache))
        return 0
    report = obslib.sync(cache, args.ref, args.extras, dry_run=args.dry_run)
    obslib.emit(report | {"credit": obslib.CREDIT})
    return 0


if __name__ == "__main__":
    obslib.run_main(main)
