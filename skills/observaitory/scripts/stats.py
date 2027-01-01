# /// script
# requires-python = ">=3.12"
# dependencies = ["polars>=2.2.0", "pyyaml>=6.0"]
# ///
"""Count the contributions of the observAItory as its pages do.

Every number comes from the official snapshots in the cache (see sync.py), with the rules of
pipeline/build.py: a contribution, result or follow-up, counts from its UTC day of publication
until the day it is withdrawn or removed. Figures end on the last full day that every source's
latest run covers, unless --as-of is given.

    totals        contributions of each source on a day, their change over 1 and 7 days
    daily         new results, new follow-ups and the total of a source, each day
    new           what was published on one day
    ai            the declared AI models and tools of a source (ai_models.yaml)
    categories    contributions by the source's own category
    contributors  the number of submitters of each source (sync.py --extras; numbers only)

    uv run stats.py totals --compare-site
    uv run stats.py daily --source skydex --since 2026-12-20
    uv run stats.py new --date 2026-12-27 --list 10

JSON on stdout; errors on stderr, with exit code 1.
"""

import argparse
import json
from collections import Counter
from datetime import date, timedelta
from typing import Any

import obslib


class Data:
    """The cache, the sources asked for, and the day figures end on."""

    def __init__(self, args: argparse.Namespace) -> None:
        self.cache = obslib.cache_dir(args.cache)
        self.manifest = obslib.require_cache(self.cache)
        self.sources = obslib.load_sources(self.cache)
        self.keys = obslib.enabled_sources(self.cache, args.include_disabled)
        if args.source:
            self.keys = [s.lower() for s in args.source]
            if unknown := [k for k in self.keys if k not in self.sources]:
                raise obslib.ObsError(f"unknown sources: {', '.join(unknown)}")
        if missing := set(self.keys) - set(obslib.synced_sources(self.manifest)):
            raise obslib.ObsError(f"not in the cache: {', '.join(sorted(missing))}; run sync.py")
        self.runs = obslib.load_runs(self.cache)
        full = obslib.last_full_day(self.runs, obslib.enabled_sources(self.cache))
        if full is None:
            raise obslib.ObsError("data/runs.json is not in the cache; run sync.py")
        self.end: date = obslib.day_arg(args.as_of) or full
        # A day after the last full one is not over at every source (spec.md §7).
        self.partial = self.end > full
        self._states: dict[str, list[obslib.Row]] = {}

    def records(self, key: str) -> list[obslib.Row]:
        """A source's records, read when first asked for (contributors needs none)."""
        if key not in self._states:
            self._states[key] = list(obslib.load_state(self.cache, key, self.manifest).values())
        return self._states[key]

    def counted(self, key: str) -> list[obslib.Row]:
        return [r for r in self.records(key) if r["kind"] in obslib.COUNTED]

    def answer(self, command: str, **body: Any) -> obslib.Row:  # noqa: ANN401
        return {
            "status": "success",
            "command": command,
            "as_of": self.end.isoformat(),
            **({"partial_day": True} if self.partial else {}),
            "data": {
                "commit": self.manifest.get("commit"),
                "synced_at": self.manifest.get("synced_at"),
            },
            **body,
            "credit": obslib.CREDIT,
        }


def total_on(records: list[obslib.Row], day: date) -> int:
    return sum(obslib.counts_on(r, day) for r in records)


def totals(d: Data, args: argparse.Namespace) -> obslib.Row:
    rows = []
    for key in d.keys:
        counted = d.counted(key)
        published = [obslib.published_day(r) for r in counted]
        live = [r for r in counted if obslib.counts_on(r, d.end)]
        rows.append(
            {
                "platform": key,
                "name": d.sources[key].get("name", key),
                "field": d.sources[key].get("field"),
                "contributions": len(live),
                "follow_ups": sum(r["kind"] == "follow_up" for r in live),
                "change_1d": len(live) - total_on(counted, d.end - timedelta(days=1)),
                "change_7d": len(live) - total_on(counted, d.end - timedelta(days=7)),
                # As the source pages: published by then, less those still counted.
                "withdrawn": sum(day <= d.end for day in published) - len(live),
                "first_contribution": min(published).isoformat() if published else None,
                "last_run": d.runs[key].isoformat() if key in d.runs else None,
                "records_stored": len(d.records(key)),
            }
        )
    rows.sort(key=lambda r: -r["contributions"])
    out = d.answer("totals", platforms=rows, sum_of_platforms=sum(r["contributions"] for r in rows))
    out["note"] = (
        "sum_of_platforms counts a work posted on several platforms once on each; the site's "
        "unique contributions count it once, from its matches across platforms."
    )
    if args.compare_site:
        out["site_comparison"] = compare_site(d, rows)
    return out


def compare_site(d: Data, rows: list[obslib.Row]) -> obslib.Row:
    """Compare with the figures of the front page (/data/pages/overview.json, not an API)."""
    try:
        overview = json.loads(obslib.http_get(f"{obslib.SITE}/data/pages/overview.json"))
        dates = overview["dates"]
    except (ValueError, KeyError, TypeError):
        raise obslib.ObsError("the site's overview.json has changed; compare by hand") from None
    if d.end.isoformat() not in dates:
        return {"compared": False, "reason": f"the site ends on {dates[-1]}, not on {d.end}"}
    at = dates.index(d.end.isoformat())
    site = {s["key"]: s["cumulative"][at] for s in overview.get("sources", [])}
    checks = [
        {
            "platform": r["platform"],
            "ours": r["contributions"],
            "site": site.get(r["platform"]),
            "agree": site.get(r["platform"]) == r["contributions"],
        }
        for r in rows
    ]
    unique = overview.get("unique")
    return {
        "compared": True,
        "site_unique_contributions": unique[at] if unique else None,
        "all_agree": all(c["agree"] for c in checks),
        "platforms": checks,
    }


def daily(d: Data, args: argparse.Namespace) -> obslib.Row:
    out = {}
    since, until = obslib.day_arg(args.since), obslib.day_arg(args.until) or d.end
    for key in d.keys:
        if not (counted := d.counted(key)):
            continue
        new = {
            k: Counter(obslib.published_day(r) for r in counted if r["kind"] == k)
            for k in obslib.COUNTED
        }
        change = Counter(obslib.published_day(r) for r in counted)
        change.subtract(obslib.day_of(r["withdrawn_at"]) for r in counted if r["withdrawn_at"])
        start = min(obslib.published_day(r) for r in counted)
        start = max(start, since) if since else start
        total = sum(n for day, n in change.items() if day < start)
        days, day = [], start
        while day <= until:
            total += change[day]
            days.append(
                {
                    "date": day.isoformat(),
                    "new_results": new["result"][day],
                    "new_follow_ups": new["follow_up"][day],
                    "total": total,
                }
            )
            day += timedelta(days=1)
        out[key] = days
    note = "New counts include what was withdrawn since, so past days never change, as on the site."
    return d.answer("daily", days=out, note=note)


def new(d: Data, args: argparse.Namespace) -> obslib.Row:
    day = obslib.day_arg(args.date) or d.end
    found = [r for k in d.keys for r in d.counted(k) if obslib.published_day(r) == day]
    kinds = Counter((r["source"], r["kind"]) for r in found)
    found.sort(key=lambda r: (r["published_at"] or r["fetched_at"], r["record_id"]), reverse=True)
    shown = ("record_id", "source", "kind", "status", "title", "url")
    return d.answer(
        "new",
        date=day.isoformat(),
        total=len(found),
        platforms={
            k: {"results": kinds[(k, "result")], "follow_ups": kinds[(k, "follow_up")]}
            for k in d.keys
            if kinds[(k, "result")] or kinds[(k, "follow_up")]
        },
        listed=[{c: r[c] for c in shown} for r in found[: args.list]],
    )


def declared_ai(records: list[obslib.Row], catalogue: obslib.Catalogue) -> obslib.Row:
    """As `build.declared_ai`: a contribution naming two models counts for each (§7.1)."""
    models: Counter[tuple[str, str]] = Counter()
    tools: Counter[tuple[str, str]] = Counter()
    no_model = no_tool = no_ai = other = stated = 0
    for record in records:
        declared = record["ai_models"] or []
        found = catalogue.classify(declared)
        names, unknown = found["names"], found["unknown"]
        stated += bool(names) or unknown
        kinds = {n["kind"] for n in names}
        models.update((n["name"], n["company"]) for n in names if n["kind"] == "model")
        tools.update((n["name"], n["company"]) for n in names if n["kind"] == "tool")
        other += unknown
        mentioned = bool(names) or unknown or obslib.NOT_NAMED in declared
        no_ai += not mentioned
        no_model += mentioned and "model" not in kinds and not unknown
        no_tool += mentioned and "tool" not in kinds

    def bars(counts: Counter[tuple[str, str]]) -> list[obslib.Row]:
        ranked = sorted(counts.items(), key=lambda i: (-i[1], i[0]))
        return [{"name": n, "company": c, "count": k} for (n, c), k in ranked]

    return {
        "total": len(records),
        "stated": stated,
        "models": bars(models),
        "tools": bars(tools),
        "other": other,
        "no_model_named": no_model,
        "no_tool_named": no_tool,
        "no_ai_stated": no_ai,
    }


def ai(d: Data, args: argparse.Namespace) -> obslib.Row:
    catalogue = obslib.Catalogue.load(d.cache)
    out = {}
    for key in d.keys:
        result = declared_ai([r for r in d.records(key) if obslib.counts_on(r, d.end)], catalogue)
        if args.top:
            result["models"], result["tools"] = (
                result["models"][: args.top],
                result["tools"][: args.top],
            )
        out[key] = result
    note = "Per platform, never added up: platforms declare AI in different ways."
    return d.answer("ai", platforms=out, note=note)


def categories(d: Data, args: argparse.Namespace) -> obslib.Row:
    """A follow-up with no category of its own takes its parent's."""
    out = {}
    for key in d.keys:
        by_id = {r["record_id"]: r for r in d.records(key)}

        def category(r: obslib.Row, by_id: dict[str, obslib.Row] = by_id) -> str | None:
            parent = by_id.get(r["parent_id"] or "")
            return r["subfield"] or (parent["subfield"] if parent else None)

        named = [category(r) for r in d.counted(key) if obslib.counts_on(r, d.end)]
        counts = Counter(c for c in named if c)
        out[key] = {
            "categories": [{"name": n, "count": c} for n, c in counts.most_common()],
            "without_category": named.count(None),
        }
    return d.answer("categories", platforms=out)


def contributors(d: Data, args: argparse.Namespace) -> obslib.Row:
    out: dict[str, obslib.Row | None] = {}
    for key in d.keys:
        path = d.cache / "data" / "contributors" / f"{key}.json"
        days = json.loads(path.read_text(encoding="utf-8"))["days"] if path.exists() else {}
        known = sorted(day for day in days if day <= d.end.isoformat())
        out[key] = {"date": known[-1], "submitters": days[known[-1]]} if known else None
    if all(v is None for v in out.values()):
        raise obslib.ObsError("no counts of submitters in the cache; run sync.py --extras")
    return d.answer("contributors", platforms=out, note="Numbers only: no names are stored.")


COMMANDS = {
    "totals": totals,
    "daily": daily,
    "new": new,
    "ai": ai,
    "categories": categories,
    "contributors": contributors,
}


def main() -> int:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--cache", help="cache folder (default: $OBSERVAITORY_CACHE)")
    common.add_argument("--source", nargs="+", metavar="KEY", help="default: every enabled one")
    common.add_argument("--as-of", help="count at the end of this UTC day (default: last full day)")
    common.add_argument("--include-disabled", action="store_true", help="also sources not shown")
    p = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    sub = p.add_subparsers(dest="command", required=True)
    t = sub.add_parser("totals", parents=[common], help="contributions of each source")
    t.add_argument("--compare-site", action="store_true", help="check against the front page")
    s = sub.add_parser("daily", parents=[common], help="each day of a source")
    s.add_argument("--since", help="first day shown")
    s.add_argument("--until", help="last day shown (default: the as-of day)")
    n = sub.add_parser("new", parents=[common], help="what was published on a day")
    n.add_argument("--date", help="UTC day (default: the as-of day)")
    n.add_argument("--list", type=obslib.whole_number, default=20, help="records listed")
    a = sub.add_parser("ai", parents=[common], help="declared AI models and tools")
    a.add_argument("--top", type=obslib.whole_number, default=15, help="largest N (0 for all)")
    sub.add_parser("categories", parents=[common], help="contributions by category")
    sub.add_parser("contributors", parents=[common], help="number of submitters")
    args = p.parse_args()
    obslib.emit(COMMANDS[args.command](Data(args), args))
    return 0


if __name__ == "__main__":
    obslib.run_main(main)
