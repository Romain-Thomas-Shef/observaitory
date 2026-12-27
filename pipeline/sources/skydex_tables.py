"""The objects of a Skydex batch, read from the data tables of its finding.

Which table is read, and which names are kept, is in spec.md §5.1 and docs/sources/skydex.md.
"""

import csv
import json
import math
import re
from collections import Counter
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from typing import Any

from pipeline.sky import SAME, catalogue, label, separation

EXTENSIONS = ("csv", "psv", "tsv")
# The usual names of the table that lists a batch's objects, in order of preference.
NAMED = tuple(f"{name}.{ext}" for name in ("catalog", "positions") for ext in EXTENSIONS)
SMALLEST = 10  # rows, for a table with another name
_DELIMITER = {"psv": "|", "tsv": "\t"}

_RA = re.compile(r"^ra(.*)$")
# Columns such as `ra_error` and `ra_hms`: not degrees on the sky.
_NOT_DEGREES = re.compile(r"_?(?:e?_?err|error|sigma|unc|std|offset|hms|hours?)\b|_(?:err|error)_")

# A name that carries its object's coordinates, with at most one word before, such as a survey.
_J_NAME = re.compile(r"(?:[\w.+-]+ )?(?:WD ?)?J\d{4,6}(?:\.?\d+)?[+\-−]\d{4,6}(?:\.\d+)?\w?")
# Columns that name the object itself. Not here: other names, hosts, neighbours, matches, and
# numbers made up for the finding.
_NAME_COLUMNS = (
    "name",
    "object_name",
    "designation",
    "iau_name",
    "at",
    "target",
    "target_name",
    "candidate",
    "label",
    "id",
    "object_id",
    "simbad_name",
    "simbad_main_id",
    "simbad_id",
    "optical_transient",
    "roman_name",
    "rname",
    "euclid_name",
    "wdjname",
    "wdj_name",
    "jname",
    "erass1",
)
# "source_id" is what Gaia calls its numbers, so "dr4_source_id" is clear without "gaia".
_GAIA_WITH_RELEASE = re.compile(r"(?:gaia_?|(?=e?dr\d_source_id$))(e?dr\d)(?:_source)?(?:_id)?")
_GAIA_BARE = ("source_id", "gaia_source_id", "gaia_id")
_GAIA_NUMBER = re.compile(r"\d{15,20}")
_GAIA_NAME = re.compile(r"\bGaia (E?DR\d) (\d{15,20})\b")
_RELEASE = re.compile(r"\bE?DR\d\b")
# Columns for the numbers of one catalogue, and what goes before a number.
_NUMBERS = {
    "tic": "TIC",
    "tic_id": "TIC",
    "toi": "TOI",
    "toi_id": "TOI",
    "kic": "KIC",
    "kic_id": "KIC",
    "epic": "EPIC",
    "epic_id": "EPIC",
    "targetid": "DESI",
    "fashi_dr2": "FASHI",
}


def degrees(ra: object, dec: object) -> list[float] | None:
    """ICRS degrees, if both are numbers in range."""
    try:
        ra, dec = float(str(ra)), float(str(dec))
    except ValueError:
        return None
    if not (math.isfinite(ra) and math.isfinite(dec)) or not (0 <= ra < 360 and -90 <= dec <= 90):
        return None
    return [ra, dec]


@dataclass(frozen=True)
class _Table:
    columns: list[str]
    rows: list[list[str]]
    ra: int
    dec: int

    def objects(self, header: Mapping[str, Any]) -> tuple[list[list[float]], list[str | None]]:
        """The positions, each once, and their names."""
        release = _release(self, header)
        found: dict[tuple[float, ...], str | None] = {}
        for row in self.rows:
            if len(row) <= max(self.ra, self.dec):
                continue
            if position := degrees(row[self.ra], row[self.dec]):
                key = tuple(position)
                found[key] = found.get(key) or _name(self.columns, row, release)
        names = list(found.values())
        return [list(p) for p in found], names if any(names) else []


def read_list(
    tables: Mapping[str, str], batch: int | None, header: Mapping[str, Any]
) -> tuple[list[list[float]], list[str | None]]:
    """The positions and names of a batch's objects, from the finding's tables by file name."""
    if not batch:
        return [], []
    # A table with more rows than the batch lists the searched sample rather than the result.
    if usual := next((name for name in NAMED if name in tables), None):
        table = _parse(usual, tables[usual])
        if table and len(table.rows) <= batch and (found := table.objects(header))[0]:
            return found
    fitting = []
    for name in sorted(tables):
        if "control" in name.lower() or batch < SMALLEST:
            continue
        table = _parse(name, tables[name])
        # The MPC's format for observations gives each its time, one object having many.
        if table and len(table.rows) == batch and "obstime" not in table.columns:
            found = table.objects(header)
            if found[0]:
                fitting.append(found)
    if not fitting:
        return [], []
    best = max(fitting, key=lambda f: (len(f[0]), sum(n is not None for n in f[1])))
    same = all(_within(positions, best[0]) for positions, _ in fitting if positions != best[0])
    return best if same else ([], [])


def _parse(name: str, text: str) -> _Table | None:
    """The table, if it has position columns: the first pair `ra…` and `dec…` (or `de…`) with the
    same ending."""
    lines = [line for line in text.splitlines() if line.strip() and not line.startswith("#")]
    try:
        delimiter = _DELIMITER.get(name.rsplit(".", 1)[-1], ",")
        rows = list(csv.reader(lines, delimiter=delimiter))
    except csv.Error:
        return None
    if not rows:
        return None
    columns = [column.strip().lstrip("\ufeff").lower() for column in rows[0]]
    for i, column in enumerate(columns):
        if (match := _RA.match(column)) and not _NOT_DEGREES.search(match[1]):
            for prefix in ("dec", "de"):
                if prefix + match[1] in columns:
                    return _Table(columns, rows[1:], i, columns.index(prefix + match[1]))
    return None


def _within(positions: list[list[float]], others: list[list[float]]) -> bool:
    """Whether each position is one of the others, to the arcminute that makes one object."""
    return all(
        any(abs(dec - o[1]) < SAME and separation((ra, dec), (o[0], o[1])) < SAME for o in others)
        for ra, dec in positions
    )


def _release(table: _Table, header: Mapping[str, Any]) -> str | None:
    """The Gaia release of the numbers in a column that does not say: the one with which the
    finding's header writes the most of them, if it is also the one it mentions the most."""
    column = next((c for c in _GAIA_BARE if c in table.columns), None)
    if column is None:
        return None
    i = table.columns.index(column)
    numbers = {row[i].strip() for row in table.rows if len(row) > i}
    text = json.dumps(header, default=str, ensure_ascii=False)
    written = Counter(r for r, n in set(_GAIA_NAME.findall(text)) if n in numbers)
    return _most(written) if _most(written) == _most(Counter(_RELEASE.findall(text))) else None


def _most(counts: Counter[str]) -> str | None:
    """The most common entry, or None if there is none or a tie."""
    first = counts.most_common(2)
    return first[0][0] if first and (len(first) == 1 or first[0][1] > first[1][1]) else None


def _name(columns: list[str], row: list[str], release: str | None) -> str | None:
    """The name of the object in a row, or None if the table gives none we can tell."""
    cells = {c: " ".join(v.split()) for c, v in zip(columns, row, strict=False)}
    given = [n for c in _NAME_COLUMNS if (v := cells.get(c)) and (n := label(v))]
    if name := next((n for n in given if catalogue(n) != "Other" and not n.isdigit()), None):
        return name
    if name := next(_numbered(cells, release), None):
        return name
    return next((n for n in given if _J_NAME.fullmatch(n)), None)


def _numbered(cells: Mapping[str, str], release: str | None) -> Iterator[str]:
    """Names made of a catalogue and the number or name in its column."""
    for column, value in cells.items():
        if match := _GAIA_WITH_RELEASE.fullmatch(column):
            number = re.sub(rf"^Gaia {match[1]} ", "", value, flags=re.I)
            if _GAIA_NUMBER.fullmatch(number):
                yield f"Gaia {match[1].upper()} {number}"
    for column in _GAIA_BARE:
        if release and _GAIA_NUMBER.fullmatch(cells.get(column, "")):
            yield f"Gaia {release} {cells[column]}"
    for column, before in _NUMBERS.items():
        value = re.sub(rf"^{before}[ -]?", "", cells.get(column, ""), flags=re.I)
        if re.fullmatch(r"[1-9]\d*(?:\.\d+)?", value) or _J_NAME.fullmatch(value):
            yield f"{before} {value}"
