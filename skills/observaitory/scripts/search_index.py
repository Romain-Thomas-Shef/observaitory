# /// script
# requires-python = ">=3.12"
# dependencies = []
# ///
"""A quick lookup through the search files of observaitory.org, with no download of the data.

NOT AN API. The files under https://observaitory.org/data/search/ are written for the site's
search page (pipeline/search.py, read by site/src/lib/search.ts, spec.md §9) and can change at
any build. For anything that matters, use query.py on the official snapshots.

It searches as the page does: a query that is an identifier (A393858, erdos 548, a DOI, an
arXiv id, ASK-2612.00020, hex:2612.00231, …) is looked up as that identifier only; otherwise
every word must start a word of the title, category or declared AI. Only active contributions
up to the site's last full day are there. A work posted on several platforms is listed once,
under its first posting, and matching follow-ups fold under their result.

    uv run search_index.py lensed quasar
    uv run search_index.py ASK-2612.00020
    uv run search_index.py erdos 1 --source lefttosolve --limit 5
    uv run search_index.py dark companion --since 2026-12-20 --field astronomy
    uv run search_index.py --info          what the files hold

JSON on stdout; errors on stderr, with exit code 1.
"""

import argparse
import json
import re
import shutil
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

import obslib

BASE = f"{obslib.SITE}/data/search/"
DIGITS = "0123456789abcdefghijklmnopqrstuvwxyz"
META_TTL = 3600  # seconds before meta.json is asked for again
DAY = re.compile(r"\d{4}-\d{2}-\d{2}")
AREA = re.compile(r"[A-Za-z][A-Za-z0-9-]*(\.[A-Za-z0-9-]+)?")
Fetch = Callable[[str], bytes | None]


def fetch_file(url: str) -> bytes | None:
    """A file of the site, or None if there is none: for a word or an identifier, a missing
    file means that nothing matches (spec.md §9)."""
    if not url.startswith(BASE):
        raise obslib.ObsError(f"refusing a URL outside {BASE}: {url}")
    try:
        return obslib.http_get(url)
    except obslib.NotFound:
        return None


def key_file(key: str, files: int) -> str:
    """FNV-1a of the code points, as `search.key_file` and search.ts `keyFile`."""
    value = 0x811C9DC5
    for char in key:
        value = ((value ^ ord(char)) * 0x01000193) & 0xFFFFFFFF
    return f"{value % files:02x}"


def file_name(prefix: str) -> str:
    return "".join(c if c.isascii() and c.isalnum() else f"~{ord(c):x}" for c in prefix)


def undelta(deltas: list[int]) -> list[int]:
    out, last = [], 0
    for step in deltas:
        last += step
        out.append(last)
    return out


class Index:
    """The site's search files of one build, cached under <cache>/index/<until>/."""

    def __init__(self, cache: Path, fetch: Fetch = fetch_file, refresh: bool = False) -> None:
        self.fetch = fetch
        self.root = cache / "index"
        self.meta = self._meta(refresh)
        self.folder = self.root / self.meta["until"]
        self.facets = self.file("facets.json")
        if self.facets is None:
            raise obslib.ObsError("the site has no search files now (no facets.json)")
        self.version = {
            rid: v for v, (_, deltas) in enumerate(self.facets["steps"]) for rid in undelta(deltas)
        }

    @staticmethod
    def _checked(meta: Any) -> obslib.Row:  # noqa: ANN401 (any JSON)
        """meta.json, if this script can read it. `until` names a folder, so it must be a day."""
        needed = ("until", "count", "chunk", "keyFiles", "sources", "fields")
        if not isinstance(meta, dict) or any(k not in meta for k in needed):
            raise obslib.ObsError(
                "the site's search files have changed; this script needs an update"
            )
        if not isinstance(meta["until"], str) or not DAY.fullmatch(meta["until"]):
            raise obslib.ObsError(f"unexpected 'until' in meta.json: {meta['until']!r}")
        return meta

    def _meta(self, refresh: bool) -> obslib.Row:
        path = self.root / "meta.json"
        if not refresh and path.exists() and time.time() - path.stat().st_mtime < META_TTL:
            try:
                return self._checked(json.loads(path.read_text(encoding="utf-8")))
            except (ValueError, obslib.ObsError):
                pass  # damaged: ask again
        body = self.fetch(BASE + "meta.json")
        if body is None:
            raise obslib.ObsError("the site has no search files now (no meta.json)")
        try:
            meta = self._checked(json.loads(body))
        except ValueError:
            raise obslib.ObsError("the site's meta.json is not JSON; try again later") from None
        obslib.write_file(path, body)
        # The files of an earlier build do not fit this one. Only folders named as a day go.
        for old in self.root.iterdir():
            if old.is_dir() and not old.is_symlink() and DAY.fullmatch(old.name):
                if old.name != meta["until"]:
                    shutil.rmtree(old)
        return meta

    def file(self, name: str) -> Any:  # noqa: ANN401 (any JSON)
        """A file of this build, from the cache if held; None if the site has none."""
        path = self.folder / name
        if path.exists():
            try:
                return json.loads(path.read_text(encoding="utf-8"))
            except (ValueError, UnicodeDecodeError):
                path.unlink(missing_ok=True)  # damaged: fetch it again
        body = self.fetch(BASE + name)
        if body is None and name.startswith("records/"):
            raise obslib.ObsError(f"no {name} on the site; it may be rebuilding, try again later")
        if body is None:
            return None
        try:
            data = json.loads(body)
        except ValueError:
            raise obslib.ObsError(f"{name} is not JSON; the site may be rebuilding") from None
        obslib.write_file(path, body)
        return data

    def with_word(self, word: str) -> set[int]:
        prefix = word[:2]
        split = self.meta.get("split", {}).get(prefix)
        if not split:
            parts = [prefix]
        elif len(word) > 2:
            parts = [word[:3]] if word[2] in split else []
        else:
            parts = [prefix] + [prefix + c for c in split]
        ids: set[int] = set()
        for part in parts:
            for w, deltas in (self.file(f"words/{file_name(part)}.json") or {}).items():
                if w.startswith(word):
                    ids.update(undelta(deltas))
        return ids

    def with_key(self, key: str) -> set[int]:
        group = self.file(f"keys/{key_file(key, self.meta['keyFiles'])}.json") or {}
        return set(undelta(group[key])) if key in group else set()

    def in_area(self, code: str) -> set[int]:
        if not AREA.fullmatch(code):
            raise obslib.ObsError(f"not an arXiv area such as math.NT or cs.LG: {code!r}")
        deltas = self.file(f"areas/{code.lower()}.json")
        return set(undelta(deltas)) if isinstance(deltas, list) else set()

    def id_range(self, since: str | None, until: str | None) -> tuple[int, int]:
        """Records are numbered newest first, so a range of days is a range of ids."""
        days, count = self.facets["days"], self.meta["count"]
        low = next((n for day, n in days if day <= until), count) if until else 0
        high = next((n for day, n in days if day < since), count) if since else count
        return low, high

    def code(self, kind: str, key: str) -> str:
        keys = [entry["key"] for entry in self.meta[kind]]
        if key not in keys:
            raise obslib.ObsError(f"unknown {kind[:-1]} {key!r}; known: {', '.join(keys)}")
        return DIGITS[keys.index(key)]

    def search(self, query: str, args: argparse.Namespace) -> obslib.Row:
        key = obslib.query_identifier(query, self.meta.get("namespaces", [])) if query else None
        ids: set[int] | None = None
        stop, letters = self.meta.get("stopWords", []), self.meta.get("letters", {})
        wanted = [] if key else list(dict.fromkeys(obslib.words(query, stop, letters)))
        filtered = any(getattr(args, k) for k in ("source", "field", "area", "since", "until"))
        # Only words that are left out: with a filter, the filter applies, as on the page (§9).
        ignored = bool(query) and not key and not wanted
        if ignored and not filtered:
            raise obslib.ObsError("the query has only words that are never searched ('the', …)")
        if key:
            ids = self.with_key(key)
        else:
            for word in wanted:
                found = self.with_word(word)
                ids = found if ids is None else ids & found
        if args.area:
            ids = self.in_area(args.area) if ids is None else ids & self.in_area(args.area)
        low, high = self.id_range(args.since, args.until)
        source = self.code("sources", args.source) if args.source else None
        field = self.code("fields", args.field) if args.field else None
        copy_of = self.facets["copyOf"]
        firsts: set[int] = set()
        matches = 0
        for rid in sorted(range(low, high) if ids is None else ids):
            if source and self.facets["source"][rid] != source:
                continue
            if field and self.facets["field"][rid] != field:
                continue
            first = copy_of.get(str(rid), rid)
            if low <= first < high:
                matches += 1
                firsts.add(first)
        # A follow-up folds under its result when both are listed; steps towards a version of a
        # problem with no result yet fold under the newest of them.
        folded: dict[int, list[int]] = {}
        listed, newest = [], {}
        for rid in sorted(firsts):
            top = self.facets["foldUnder"].get(str(rid))
            version = self.version.get(rid)
            if top is not None and top in firsts:
                folded.setdefault(top, []).append(rid)
            elif version is not None and version in newest:
                folded.setdefault(newest[version], []).append(rid)
            else:
                if version is not None:
                    newest[version] = rid
                listed.append(rid)
        return {
            "identifier": key,
            "words_ignored": ignored,
            "matches": matches,
            "copies": matches - len(firsts),
            "ids": listed,
            "folded": folded,
        }

    def describe(self, rid: int, folded: list[int]) -> obslib.Row:
        title, url, day, also = self.file(f"records/{rid // self.meta['chunk']}.json")[
            rid % self.meta["chunk"]
        ]
        source = self.meta["sources"][DIGITS.index(self.facets["source"][rid])]
        item = {
            "title": title,
            "url": url,
            "published": day,
            "platform": source["key"],
            "platform_name": source["name"],
            "field": self.meta["fields"][DIGITS.index(self.facets["field"][rid])]["key"],
            "kind": "follow_up" if self.facets["kind"][rid] == "f" else "result",
            "also_posted_on": [
                {"platform": self.meta["sources"][s]["key"], "url": u} for s, u in also
            ],
        }
        if folded:
            item["steps_folded" if source.get("steps") else "follow_ups_folded"] = len(folded)
        if (version := self.version.get(rid)) is not None:
            item["towards"] = self.facets["steps"][version][0]
        return item


def main() -> int:
    p = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    p.add_argument("query", nargs="*", help="words, or one identifier")
    p.add_argument("--source", help="platform key: skydex, lefttosolve, aixiv, …")
    p.add_argument("--field", help="field key: mathematics, astronomy, …")
    p.add_argument("--area", help="arXiv area, such as math.NT or cs.LG")
    p.add_argument("--since", help="first posted on this UTC day or later (YYYY-MM-DD)")
    p.add_argument("--until", help="first posted on this UTC day or earlier (YYYY-MM-DD)")
    p.add_argument("--limit", type=obslib.whole_number, default=20, help="entries (default 20)")
    p.add_argument("--offset", type=obslib.whole_number, default=0)
    p.add_argument("--info", action="store_true", help="say what the files hold, and stop")
    p.add_argument("--refresh", action="store_true", help="ask for meta.json again now")
    p.add_argument("--cache", help="cache folder (default: $OBSERVAITORY_CACHE)")
    args = p.parse_args()
    for day in (args.since, args.until):
        if day and not DAY.fullmatch(day):
            raise obslib.ObsError(f"not a day as YYYY-MM-DD: {day}")
        obslib.day_arg(day)
    index = Index(obslib.cache_dir(args.cache), refresh=args.refresh)
    meta = index.meta
    if args.info:
        keys = ("until", "count", "sources", "fields", "areas", "namespaces")
        info = {k: meta.get(k) for k in keys}
        obslib.emit({"status": "success", **info, "not_an_api": True, "credit": obslib.CREDIT})
        return 0
    query = " ".join(args.query)
    if not (query or args.source or args.field or args.area or args.since or args.until):
        raise obslib.ObsError("give a query, or at least one filter (see --help)")
    hits = index.search(query, args)
    page = hits["ids"][args.offset : args.offset + args.limit]
    obslib.emit(
        {
            "status": "success",
            "read_from": f"{BASE} (the site's search files, not an API)",
            "index_until": meta["until"],
            "query": query,
            "identifier_key": hits["identifier"],
            **(
                {"note": "the words of the query are never searched"}
                if hits["words_ignored"]
                else {}
            ),
            "matches": hits["matches"],
            "entries": len(hits["ids"]),
            "copies_folded": hits["copies"],
            "returned": len(page),
            "offset": args.offset,
            "results": [index.describe(rid, hits["folded"].get(rid, [])) for rid in page],
            "credit": obslib.CREDIT,
        }
    )
    return 0


if __name__ == "__main__":
    obslib.run_main(main)
