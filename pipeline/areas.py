"""The files of the "Mathematics, by area" and "Computer science, by area" observations
(spec.md §8.4): contributions in each of arXiv's areas of a field, every source added together.

The areas come from the arXiv codes or area names that sources give. Left to Solve's own subjects
are sorted into arXiv's areas through `areas.yaml`, kept by hand.
"""

import re
from collections import Counter
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date, timedelta
from functools import cache
from pathlib import Path
from typing import Any

import yaml

from pipeline import crossmatch
from pipeline.build import _published
from pipeline.config import Source
from pipeline.records import Record

LIST_FILE = Path(__file__).resolve().parent.parent / "areas.yaml"
# The file of each field, by its key in records.
FILES = {"mathematics": "mathematics.json", "computer_science": "computer-science.json"}


@dataclass(frozen=True)
class Field:
    """One field's arXiv areas, and Left to Solve's subjects in it."""

    key: str
    prefix: str
    names: dict[str, str]
    lefttosolve: dict[str, str]
    no_area: frozenset[str]

    def by_name(self, name: str) -> str | None:
        """The area with this name, case aside."""
        return {v.lower(): k for k, v in self.names.items()}.get(name.lower())

    def subject(self, name: str) -> str | None:
        """The area of a Left to Solve subject: the one with its name, else the listed one."""
        return self.by_name(name) or self.lefttosolve.get(name)

    def has_subject(self, name: str) -> bool:
        return self.subject(name) is not None or name in self.no_area

    def has_code(self, code: str) -> bool:
        return code.startswith(self.prefix + ".")


@dataclass(frozen=True)
class Areas:
    fields: dict[str, Field]
    aliases: dict[str, str]

    def code(self, code: str) -> str:
        return self.aliases.get(code, code)


def load(path: Path) -> Areas:
    data = yaml.safe_load(path.read_text())
    fields = {}
    for key, entry in data["fields"].items():
        names = {str(k): str(v) for k, v in entry["areas"].items()}
        listed = {str(k): str(v) for k, v in (entry.get("lefttosolve") or {}).items()}
        if unknown := sorted(set(listed.values()) - set(names)):
            raise ValueError(f"{path.name}: Left to Solve subjects sent to unknown areas {unknown}")
        fields[key] = Field(
            key, str(entry["prefix"]), names, listed, frozenset(entry.get("no_area") or [])
        )
    return Areas(fields, {str(k): str(v) for k, v in (data.get("aliases") or {}).items()})


@cache
def default() -> Areas:
    """The list in `areas.yaml`, read once."""
    return load(LIST_FILE)


def _first(record: Record, prefix: str) -> str | None:
    found = [i[len(prefix) :] for i in record.identifiers if i.startswith(prefix)]
    return found[0] if found else None


# Where each source gives an arXiv code.
CODES = {"hexagon": "subject: ", "palomar": "arXiv class: "}
# Sources whose subfield is the name of an arXiv area, for records in the field.
NAMED = {"aixiv", "clawxiv"}


def _read(record: Record, field: Field, areas: Areas) -> tuple[bool, set[str]]:
    """Whether a record is in the field, and its areas there. Left to Solve is read apart."""
    code: str | None = None
    if record.source in CODES:
        code = _first(record, CODES[record.source])
    elif record.source == "askully":
        found = re.search(r"\(([a-z-]+\.[A-Za-z]{2})\)", record.subfield or "")
        code = found.group(1) if found else None
    if record.source in CODES or record.source == "askully":
        code = areas.code(code) if code else None
        if not code or not field.has_code(code):
            return False, set()
        return True, {code} if code in field.names else set()
    if record.field != field.key:
        return False, set()
    if record.source in NAMED and record.subfield and (area := field.by_name(record.subfield)):
        return True, {area}
    # clawXiv names some areas outside the field ("Neurons and cognition"): not in it.
    return record.source != "clawxiv", set()


def _field_file(
    sources: Mapping[str, Source],
    docs: list[Record],
    entities: list[crossmatch.Entity],
    end: date,
    field: Field,
    areas: Areas,
) -> tuple[dict[str, Any], dict[str, list[str]]]:
    """The field's file, and the records counted in each of its areas."""
    by_id = {r.record_id: r for r in docs}
    uncategorised = elsewhere = 0
    unmatched: Counter[str] = Counter()
    found: dict[str, set[str]] = {}
    no_area: Counter[str] = Counter()
    for record in docs:
        if record.source == "lefttosolve":
            if record.subjects is None:  # stored before subjects were read
                continue
            if not record.subjects:
                uncategorised += 1
                continue
            mine = {a for s in record.subjects if (a := field.subject(s))}
            for s in record.subjects:
                if not any(f.has_subject(s) for f in areas.fields.values()):
                    unmatched[s] += 1
            inside = any(field.has_subject(s) for s in record.subjects)
            if not inside:
                elsewhere += any(
                    f.has_subject(s) for s in record.subjects for f in areas.fields.values()
                )
                continue
        else:
            inside, mine = _read(record, field, areas)
            if not inside:
                continue
        if mine:
            found[record.record_id] = mine
        else:
            no_area[record.source] += 1

    # A work posted on several sources counts once, under its first posting with an area.
    skip: set[str] = set()
    for entity in entities:
        if entity.kind != "work":
            continue
        members = sorted((by_id[i] for i in entity.record_ids if i in by_id), key=crossmatch.posted)
        skip.update(r.record_id for r in [r for r in members if r.record_id in found][1:])

    count: Counter[str] = Counter()
    # Contributions of the last 7 days, the last full day included, as "in 7 days" elsewhere.
    week: Counter[str] = Counter()
    first_day = end - timedelta(days=6)
    per_source: Counter[str] = Counter()
    members: dict[str, list[str]] = {}
    for record_id, mine in found.items():
        if record_id in skip:
            continue
        per_source[by_id[record_id].source] += 1
        count.update(mine)
        if _published(by_id[record_id]) >= first_day:
            week.update(mine)
        for area in mine:
            members.setdefault(area, []).append(record_id)
    order = sorted(count, key=lambda a: (-count[a], a))

    def named(counter: Counter[str]) -> list[list[Any]]:
        ranked = sorted(counter.items(), key=lambda i: (-i[1], i[0]))
        return [[sources[k].name if k in sources else k, n] for k, n in ranked]

    data = {
        "until": end.isoformat(),
        "total": sum(per_source.values()),
        "known": len(field.names),
        # Code, name, contributions, and those of the last 7 days.
        "areas": [[a, field.names[a], count[a], week[a]] for a in order],
        "sources": named(per_source),
        "copies": len(skip),
        "noArea": named(no_area),
        # Left to Solve proofs marked "Uncategorised", or whose subjects are all in other fields.
        "uncategorised": uncategorised,
        "elsewhere": elsewhere,
        "unmatched": sorted(unmatched),
        "list": [[s, a, field.names[a]] for s, a in sorted(field.lefttosolve.items())],
    }
    return data, members


@dataclass(frozen=True)
class Built:
    """The files of the pages, and for the search each area's name and counted records."""

    files: dict[str, Any]
    names: dict[str, str]
    members: dict[str, list[str]]


def build(
    sources: Mapping[str, Source],
    records: Iterable[Record],
    entities: Iterable[crossmatch.Entity],
    end: date,
    areas: Areas,
) -> Built:
    """Each field's file, for the active records up to `end`, and what the search needs."""
    docs = [r for r in records if r.status == "active" and _published(r) <= end]
    works = [e for e in entities if e.kind == "work"]
    out: dict[str, Any] = {}
    names: dict[str, str] = {}
    members: dict[str, list[str]] = {}
    for key, field in areas.fields.items():
        if key not in FILES:
            continue
        out[FILES[key]], mine = _field_file(sources, docs, works, end, field, areas)
        members |= mine
        names |= {code: field.names[code] for code in mine}
    return Built(out, names, members)


def files(
    sources: Mapping[str, Source],
    records: Iterable[Record],
    entities: Iterable[crossmatch.Entity],
    end: date,
    areas: Areas,
) -> dict[str, Any]:
    """`mathematics.json` and `computer-science.json`, for the active records up to `end`."""
    return build(sources, records, entities, end, areas).files
