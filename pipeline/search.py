"""Write the site's search files: an index split into small files (spec.md §9).

The data of the front page and source pages (spec.md §7, in `pages/`) and of the observations
(spec.md §8.4, in `erdos/`, `oeis/`, `sky/` and `ai/`) is written next to them, from the same
records.

A query fetches only the files for its words, plus the records it shows, so the transfer stays
small however many records there are. The page (`site/src/lib/search.ts`) reads words with the
same rules as `words` below: the stop words and extra letters travel in `meta.json`.
"""

import argparse
import json
import os
import re
import sys
import unicodedata
from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

from pipeline import ai_models, ai_open, ai_pairs, ai_weeks, areas, crossmatch, erdos, oeis, sky
from pipeline.build import FIELD_NAMES, _published, last_full_day, page_files
from pipeline.config import SOURCES_FILE, Source, load_sources
from pipeline.records import Record
from pipeline.store import load_runs, load_state

REPOSITORY = Path(__file__).resolve().parent.parent
OUT = REPOSITORY / "site" / "public" / "data" / "search"

# Common English words that would match most titles and tell nothing.
STOP_WORDS = sorted(
    "a an and are as at be by for from in into is it its of on or that the this to via with".split()
)
# Letters that Unicode does not split into a plain letter and an accent.
LETTERS = {"ß": "ss", "æ": "ae", "œ": "oe", "ø": "o", "ł": "l", "đ": "d", "ð": "d", "þ": "th"}
# The folders written next to the search files.
FOLDERS = ("pages", "erdos", "oeis", "sky", "ai", "areas")
CHUNK = 1000  # records in one records/<n>.json file
SPLIT_OVER = 150_000  # bytes: a group of words larger than this is split by its third character
KEY_FILES = 256
# Sources whose own ids are searched. The others name records by problem (Left to Solve) or in
# words (Skydex, openai/math).
OWN_IDS = {"hexagon", "aixiv", "clawrxiv", "clawxiv", "askully", "palomar", "proofxiv"}
# Declared AI that names nothing; its words would match half the records.
_NOT_WORDS = {ai_models.NOT_NAMED, ai_models.OTHER}
_WORD = re.compile(r"[^\W_]+")


def fold(text: str) -> str:
    """Lower case, with accents removed: "Erdős" becomes "erdos"."""
    # Lower case comes last: "𝔽" has none of its own, and only becomes "F" once normalised.
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c)).lower()
    return "".join(LETTERS.get(c, c) for c in text)


def words(text: str) -> list[str]:
    """The words of a text that are searched: two characters or more, not a stop word."""
    stop = set(STOP_WORDS)
    return [w for w in _WORD.findall(fold(text)) if len(w) > 1 and w not in stop]


def key_file(key: str) -> str:
    """The file an identifier is in: FNV-1a of its code points, as two hex digits."""
    value = 0x811C9DC5
    for char in key:
        value = ((value ^ ord(char)) * 0x01000193) & 0xFFFFFFFF
    return f"{value % KEY_FILES:02x}"


def file_name(prefix: str) -> str:
    """A file name for the first characters of words: other characters as ~<hex>."""
    return "".join(c if c.isascii() and c.isalnum() else f"~{ord(c):x}" for c in prefix)


def _deltas(ids: Iterable[int]) -> list[int]:
    out, last = [], 0
    for value in sorted(set(ids)):
        out.append(value - last)
        last = value
    return out


def _keys(record: Record) -> set[str]:
    """Identifiers of the record, from the canonical keys of spec §6.1 (not title keys)."""
    return {key for _, key in crossmatch.keys(record) if not key.startswith("title:")}


@dataclass(frozen=True)
class Files:
    """Every search file, by its path under the search folder."""

    files: dict[str, Any]

    def write(self, out: Path) -> None:
        """Remove the files left from an earlier index, then write every file.

        In that order, as on a Mac `Op.json` and `op.json` are the same file. Files are
        overwritten in place rather than the folder replaced: a running dev server can lose
        track of files that are deleted and written again at once."""
        for old in list(out.rglob("*.json")) if out.exists() else []:
            if old.relative_to(out).as_posix() not in self.files:
                old.unlink()
        for path, data in self.files.items():
            target = out / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")))


def index(
    sources: Mapping[str, Source],
    records: Iterable[Record],
    entities: Iterable[crossmatch.Entity],
    end: date,
    by_area: areas.Built | None = None,
) -> Files:
    """Build the search files for the active records published up to `end`, with a file for
    each arXiv area of `by_area` (spec.md §9)."""
    docs = sorted(
        (r for r in records if r.status == "active" and _published(r) <= end),
        key=crossmatch.posted,
        reverse=True,
    )
    number = {r.record_id: n for n, r in enumerate(docs)}
    by_id = {r.record_id: r for r in docs}
    source_keys = [key for key in sources if any(r.source == key for r in docs)]
    field_keys = sorted({r.field for r in docs})

    # Postings of the same work fold under the first one (spec §9); every identifier of a work or
    # problem finds all its records.
    def source_of(rid: str) -> str:
        return rid.split(":", 1)[0]

    copies: dict[str, list[str]] = {}
    copy_of: dict[str, str] = {}
    shared_keys: dict[str, set[str]] = defaultdict(set)
    for entity in entities:
        members = [rid for rid in entity.record_ids if rid in number]
        for rid in members:
            shared_keys[rid] |= {entity.key, *entity.aliases}
        if entity.kind == "work" and len(members) > 1:
            # Records are numbered newest first, so the first posting has the highest number.
            first, *rest = sorted(members, key=lambda rid: -number[rid])
            copies[first] = rest
            copy_of.update(dict.fromkeys(rest, first))

    def posted_also(record: Record) -> list[list[Any]]:
        return [
            [source_keys.index(source_of(rid)), by_id[rid].url]
            for rid in copies.get(record.record_id, [])
        ]

    # A follow-up folds under the result at the top of its chain, if that result is searched.
    # Without one (a step towards a version of a problem with no accepted result yet), it is
    # listed with the other steps towards that version, which fold together on the page.

    def top(record: Record) -> Record:
        seen = set()
        while record.kind == "follow_up" and record.parent_id not in seen:
            seen.add(record.parent_id)
            parent = by_id.get(record.parent_id or "")
            if parent is None:
                break
            record = parent
        return record

    word_ids: dict[str, list[int]] = defaultdict(list)
    key_ids: dict[str, list[int]] = defaultdict(list)
    fold_under: dict[str, int] = {}
    steps: dict[str, list[int]] = defaultdict(list)
    days: list[list[Any]] = []
    for n, record in enumerate(docs):
        day = _published(record).isoformat()
        if not days or days[-1][0] != day:
            days.append([day, n])
        text = [record.title, record.subfield or ""]
        text += [m for m in record.ai_models or [] if m not in _NOT_WORDS]
        for word in set(words(" ".join(text))):
            word_ids[word].append(n)
        own = set() if record.source in OWN_IDS else {crossmatch._own_key(record)}
        for key in _keys(record) - own | shared_keys[record.record_id]:
            key_ids[key].append(n)
        if record.kind == "follow_up":
            head = top(record)
            if head.kind == "result":
                fold_under[str(n)] = number[head.record_id]
            elif head.parent_id:
                steps[head.parent_id].append(n)

    files: dict[str, Any] = {}
    split: dict[str, list[str]] = {}
    groups: dict[str, dict[str, list[int]]] = defaultdict(dict)
    for word in sorted(word_ids):
        groups[word[:2]][word] = _deltas(word_ids[word])
    for prefix, group in groups.items():
        if len(json.dumps(group)) <= SPLIT_OVER:
            files[f"words/{file_name(prefix)}.json"] = group
            continue
        parts: dict[str, dict[str, list[int]]] = defaultdict(dict)
        for word, ids in group.items():
            parts[word[:3]][word] = ids
        split[prefix] = sorted(p[2:] for p in parts if len(p) == 3)
        for part, content in parts.items():
            files[f"words/{file_name(part)}.json"] = content
    keyed: dict[str, dict[str, list[int]]] = defaultdict(dict)
    for key in sorted(key_ids):
        keyed[key_file(key)][key] = _deltas(key_ids[key])
    for name, content in keyed.items():
        files[f"keys/{name}.json"] = content

    # Each area's records, from the step that counts them on the pages by area.
    area_names = by_area.names if by_area else {}
    for code, members in (by_area.members if by_area else {}).items():
        ids = sorted(number[rid] for rid in members if rid in number)
        files[f"areas/{code.lower()}.json"] = _deltas(ids)

    for start in range(0, len(docs), CHUNK):
        files[f"records/{start // CHUNK}.json"] = [
            [
                r.title,
                r.url,
                _published(r).isoformat(),
                posted_also(r),
            ]
            for r in docs[start : start + CHUNK]
        ]
    digits = "0123456789abcdefghijklmnopqrstuvwxyz"
    files["facets.json"] = {
        "source": "".join(digits[source_keys.index(r.source)] for r in docs),
        "field": "".join(digits[field_keys.index(r.field)] for r in docs),
        "kind": "".join("f" if r.kind == "follow_up" else "r" for r in docs),
        "foldUnder": fold_under,
        "copyOf": {str(number[rid]): number[first] for rid, first in copy_of.items()},
        "days": days,
        # Each version without a result, by name, with its steps.
        "steps": [
            [version.split(":", 1)[-1], _deltas(ids)]
            for version, ids in sorted(steps.items())
            if len(ids) > 1
        ],
    }
    files["meta.json"] = {
        "count": len(docs),
        "until": end.isoformat(),
        "chunk": CHUNK,
        "keyFiles": KEY_FILES,
        "sources": [
            {"key": k, "name": sources[k].name, "steps": sources[k].steps} for k in source_keys
        ],
        "fields": [{"key": k, "name": FIELD_NAMES.get(k, k)} for k in field_keys],
        # arXiv areas with at least one contribution, by code.
        "areas": [{"key": code, "name": name} for code, name in sorted(area_names.items())],
        "namespaces": sorted({key.split(":", 1)[0] for key in key_ids}),
        "split": split,
        "stopWords": STOP_WORDS,
        "letters": LETTERS,
    }
    return Files(files)


def build_search(
    root: Path, sources: Mapping[str, Source], out: Path = OUT, kind: str = "official"
) -> int:
    """Write the search files for the records under `root`, and the files of the pages
    and observations in `FOLDERS` next to them; return how many records are searched.

    With no records, the files of an earlier build are removed."""
    sources = {key: source for key, source in sources.items() if source.enabled}
    runs = {key: run for key, run in load_runs(root).items() if key in sources}
    if not runs:
        for folder in (out, *(out.parent / name for name in FOLDERS)):
            Files({}).write(folder)
        return 0
    end = last_full_day(runs.values())
    records = [r for key in runs for r in load_state(root, key).values()]
    overrides = crossmatch.load_overrides(root / "overrides.yaml")
    entities = crossmatch.match([r for r in records if _published(r) <= end], overrides)
    by_area = areas.build(sources, records, entities, end, areas.default())
    files = index(sources, records, entities, end, by_area)
    files.write(out)
    pages = page_files(root, sources, runs, records, entities, end, kind)
    Files(pages).write(out.parent / "pages")
    Files(erdos.files(sources, records, entities, end)).write(out.parent / "erdos")
    Files(oeis.files(sources, records, end)).write(out.parent / "oeis")
    Files(sky.files(sources, records, entities, end)).write(out.parent / "sky")
    catalogue = ai_models.default()
    ai = (
        ai_weeks.files(sources, records, end, catalogue)
        | ai_pairs.files(sources, records, end, catalogue)
        | ai_open.files(sources, records, end, catalogue)
    )
    Files(ai).write(out.parent / "ai")
    Files(by_area.files).write(out.parent / "areas")
    return files.files["meta.json"]["count"]


def data_kind(asked: str | None, repository: Path = REPOSITORY) -> str:
    """The data the site is built from, chosen as in site/src/lib/data.ts: official unless
    `local` or `example` is asked for, or there is no official data yet."""
    if asked == "local":
        return "local"
    official = (repository / "data" / "runs.json").exists()
    return "official" if asked != "example" and official else "example"


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="pipeline.search", description=__doc__)
    parser.add_argument(
        "--data",
        choices=["official", "local", "example"],
        default=os.environ.get("OBSERVAITORY_DATA") or None,
        help="the site's data, as OBSERVAITORY_DATA (default): example data has no search",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=OUT,
        help="folder to write; files of an earlier index are removed",
    )
    args = parser.parse_args(argv)
    kind = data_kind(args.data)
    if kind == "example":
        for folder in (args.out, *(args.out.parent / name for name in FOLDERS)):
            Files({}).write(folder)
        print("Example data: no search files.")
        return 0
    root = REPOSITORY / ("local-data" if kind == "local" else "data")
    count = build_search(root, load_sources(SOURCES_FILE), args.out, kind)
    if not count:
        print(f"No records under {root}; no search files written.", file=sys.stderr)
        return 0
    print(f"Search files for {count} records written to {args.out}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
