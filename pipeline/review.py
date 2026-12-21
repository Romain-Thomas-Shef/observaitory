"""Write the title proposals of the official data for the review page (spec.md §6.2, §10.1).

The page runs only in the dev server (`npm run review` in site/). Proposals are worked out
afresh from the stored records and `data/overrides.yaml`, so a pair decided there is gone."""

import argparse
import json
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from pipeline import crossmatch
from pipeline.build import _published, last_full_day
from pipeline.config import SOURCES_FILE, Source, load_sources
from pipeline.records import Record
from pipeline.store import load_runs, load_state

REPOSITORY = Path(__file__).resolve().parent.parent
OUT = REPOSITORY / "local-data" / "review" / "proposals.json"


def _side(record: Record, sources: Mapping[str, Source]) -> dict[str, Any]:
    return {
        "id": record.record_id,
        "platform": sources[record.source].name,
        "title": record.title,
        "url": record.url,
        "date": _published(record).isoformat(),
    }


def pairs(root: Path, sources: Mapping[str, Source]) -> list[dict[str, Any]]:
    """Every proposal under `root`, highest score first, with what a person needs to decide."""
    sources = {key: source for key, source in sources.items() if source.enabled}
    runs = {key: run for key, run in load_runs(root).items() if key in sources}
    if not runs:
        return []
    end = last_full_day(runs.values())
    records = [r for key in runs for r in load_state(root, key).values()]
    counted = [r for r in records if _published(r) <= end]
    overrides = crossmatch.load_overrides(root / "overrides.yaml")
    entities = crossmatch.match(counted, overrides)
    found = crossmatch.proposals(counted, entities, overrides)
    by_id = {r.record_id: r for r in counted}
    rows = [
        {
            "a": _side(by_id[row["record_a"]], sources),
            "b": _side(by_id[row["record_b"]], sources),
            "score": row["score"],
        }
        for row in found.iter_rows(named=True)
    ]
    return sorted(rows, key=lambda row: (-row["score"], row["a"]["id"], row["b"]["id"]))


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="pipeline.review", description=__doc__)
    parser.add_argument("--out", type=Path, default=OUT, help="file to write")
    args = parser.parse_args(argv)
    rows = pairs(REPOSITORY / "data", load_sources(SOURCES_FILE))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(rows, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"{len(rows)} proposals written to {args.out}.", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
