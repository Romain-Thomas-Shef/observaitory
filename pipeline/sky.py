"""The file of the sky map (spec.md §8.4): where on the sky the objects of astronomy
contributions are, and which contributions are about each one.

Positions come from the sources only: the position a source gives, the Gaia source number, or a
name that carries its coordinates. Nothing is looked up in a catalogue.
"""

import math
import re
from collections import Counter
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from datetime import date
from typing import Any

from pipeline import crossmatch
from pipeline.build import _published
from pipeline.config import Source
from pipeline.records import Record

FIELD = "astronomy"
# Positions of moving bodies hold only for one time, so they have no place on a fixed map.
LEFT_OUT = {"Solar System"}
SAME = 1 / 60  # degrees: closer positions are one object
CATALOGUES = 8  # catalogues named in the colouring; the rest are "Other"

# The catalogue of an identifier, by how it starts.
_CATALOGUE = [
    ("Gaia", r"Gaia\b"),
    ("TIC", r"TIC\b"),
    ("TOI", r"TOI\b"),
    ("2MASS", r"2MASS"),
    ("WISE", r"(?:All|Cat|C)?WISEA?\b"),
    ("HD", r"HD\b"),
    ("HIP", r"HIP\b"),
    ("KIC", r"(?:KIC|KOI|Kepler)\b"),
    ("EPIC", r"(?:EPIC|K2)\b"),
    ("ZTF", r"ZTF"),
    ("SDSS", r"SDSS"),
    ("Roman", r"Roman\b(?!.*\bprogram)"),  # not an observing programme's number
    ("Euclid", r"(?:EUCL|Euclid)"),
    ("DESI", r"DESI\b"),
    ("NGC / IC", r"(?:NGC|IC)\s?\d"),
    ("PSR", r"PSR\b"),
    ("Fermi", r"[34]FG[LH]\b"),
    ("VLASS", r"VLASS"),
    ("RACS", r"RACS\b"),
    ("eRASS", r"\d?eRASS"),
    ("LAMOST", r"LAMOST"),
    ("TYC", r"TYC\b"),
    ("Gliese", r"(?:GJ|Gl|Gliese)\b"),
    ("FASHI", r"FASHI\b"),
    ("UCAC", r"UCAC\d"),
    ("BD / CD / CPD", r"(?:BD|CD|CPD)\s?[+\-−]\s?\d"),
    ("Pan-STARRS", r"(?:PS1\s|PSO\s|PS\sJ)"),
    ("WD", r"WD\s?J?\d"),
    ("ASAS-SN", r"ASAS-?SN"),
    ("SkyMapper", r"(?:SkyMapper|SMSS)\b"),
    ("AT / SN", r"(?:AT|SN)\s?\d{4}[A-Za-z]"),
    ("GALEX", r"GALEX\b"),
    ("PGC", r"PGC\b"),
    ("APASS", r"APASS\b"),
    ("OGLE", r"OGLE"),
    ("WDS", r"WDS\b"),
    ("SAO", r"SAO\b"),
]
_GAIA = re.compile(r"\bGaia\s+(DR\d|EDR3)\s+(\d{15,20})\b")
# Seconds may have their decimals without a point, as in 2MASS J05082729−2101444.
_J = re.compile(
    r"\bJ(\d{2})(\d{2})(\d{2}(?:\.?\d+)?|\.\d+)?\s?([+\-−])(\d{2})(\d{2})?(\d{2}(?:\.?\d+)?|\.\d+)?"
)
_ICRS = re.compile(r"^ICRS\s+(\d+(?:\.\d+)?)\s+([+\-−]?\d+(?:\.\d+)?)")
_RADEC = re.compile(
    r"\bRA\s*[=:]?\s*(\d+\.\d+)\s*(?:deg)?\s*,?\s*Dec\s*[=:]?\s*([+\-−]?\d+\.\d+)", re.I
)
# Equatorial (ICRS) to galactic coordinates.
_GALACTIC = (
    (-0.0548755604162154, -0.8734370902348850, -0.4838350155487132),
    (0.4941094278755837, -0.4448296299600112, 0.7469822444972189),
    (-0.8676661490190047, -0.1980763734312015, 0.4559837761750669),
)


def catalogue(identifier: str) -> str:
    """The catalogue an identifier comes from, or "Other"."""
    text = identifier.strip()
    return next((name for name, start in _CATALOGUE if re.match(start, text, re.I)), "Other")


def label(identifier: str | None) -> str | None:
    """An object's name as shown: its first name, without the remarks a source adds in brackets
    or after a semicolon. A reference to a pull request names no object."""
    if identifier is None:
        return None
    text = re.sub(r"^Lead:\s*", "", identifier.strip())
    if re.match(r"Skydex PR\b", text):
        return None
    return re.split(r"\s=\s|\s\(|;", text)[0].strip() or text


def catalogues_named(identifiers: Iterable[str]) -> set[str]:
    """Every catalogue these identifiers name; one may hold several names of an object, as in
    "KIC 6448982 = Gaia DR4 2077614911039516928" or "HD 113770 (Gaia DR4 …)"."""
    parts = (p for i in identifiers for p in re.split(r"[=(,;]", i) if re.search(r"\d", p))
    return {catalogue(p) for p in parts} - {"Other"}


def _compress(bits: int) -> int:
    """Every other bit of a number, from the lowest."""
    out, i = 0, 0
    while bits:
        out |= (bits & 1) << i
        bits >>= 2
        i += 1
    return out


def healpix_nested(order: int, pixel: int) -> tuple[float, float]:
    """The centre of a nested HEALPix pixel, as (longitude, latitude) in degrees."""
    nside = 1 << order
    per_face = nside * nside
    pixels = 12 * per_face
    face, inside = pixel >> (2 * order), pixel & (per_face - 1)
    x, y = _compress(inside), _compress(inside >> 1)
    ring = (2, 2, 2, 2, 3, 3, 3, 3, 4, 4, 4, 4)[face] * nside - x - y - 1
    if ring < nside:
        n, z, shift = ring, 1 - ring * ring * 4 / pixels, 0
    elif ring > 3 * nside:
        n = 4 * nside - ring
        z, shift = n * n * 4 / pixels - 1, 0
    else:
        n, z, shift = nside, (2 * nside - ring) * 8 * nside / pixels, (ring - nside) & 1
    j = ((1, 3, 5, 7, 0, 2, 4, 6, 1, 3, 5, 7)[face] * n + x - y + 1 + shift) // 2
    if j > 4 * nside:
        j -= 4 * nside
    if j < 1:
        j += 4 * nside
    longitude = (j - (shift + 1) / 2) * 90 / n
    return longitude % 360, 90 - math.degrees(math.acos(z))


def gaia(source_id: int) -> tuple[float, float]:
    """Where a Gaia source is, to about an arcminute: its number holds its HEALPix level-12
    pixel."""
    return healpix_nested(12, source_id >> 35)


def _point(digits: str | None) -> str | None:
    """Seconds written without their decimal point get it back after two digits."""
    if digits and "." not in digits and len(digits) > 2:
        return f"{digits[:2]}.{digits[2:]}"
    return digits


def _j_name(match: re.Match[str]) -> tuple[float, float]:
    hours, minutes, seconds, sign, degrees, arcmin, arcsec = match.groups()
    seconds, arcsec = _point(seconds), _point(arcsec)
    minutes_ = float(minutes) + (float(seconds) if seconds and seconds[0] == "." else 0)
    seconds_ = float(seconds) if seconds and seconds[0] != "." else 0
    arcmin_ = (float(arcmin) if arcmin else 0) + (
        float(arcsec) if arcsec and arcsec[0] == "." else 0
    )
    arcsec_ = float(arcsec) if arcsec and arcsec[0] != "." else 0
    ra = 15 * (int(hours) + minutes_ / 60 + seconds_ / 3600)
    dec = int(degrees) + arcmin_ / 60 + arcsec_ / 3600
    return ra, -dec if sign in "-−" else dec


def named_positions(identifier: str) -> tuple[float, float] | None:
    """The position a name carries: `ICRS <ra> <dec>`, `RA … Dec …`, or a `J` name."""
    if match := _ICRS.match(identifier.strip()) or _RADEC.search(identifier):
        ra, dec = float(match[1]), float(match[2].replace("−", "-"))
    elif match := _J.search(identifier):
        ra, dec = _j_name(match)
    else:
        return None
    return (ra, dec) if 0 <= ra < 360 and -90 <= dec <= 90 else None


def separation(a: tuple[float, float], b: tuple[float, float]) -> float:
    """The angle between two positions, in degrees."""
    ra1, dec1, ra2, dec2 = map(math.radians, (*a, *b))
    cos = math.sin(dec1) * math.sin(dec2) + math.cos(dec1) * math.cos(dec2) * math.cos(ra1 - ra2)
    return math.degrees(math.acos(max(-1.0, min(1.0, cos))))


def galactic(ra: float, dec: float) -> tuple[float, float]:
    """Galactic longitude and latitude, in degrees."""
    a, d = math.radians(ra), math.radians(dec)
    v = (math.cos(d) * math.cos(a), math.cos(d) * math.sin(a), math.sin(d))
    x, y, z = (sum(row[i] * v[i] for i in range(3)) for row in _GALACTIC)
    return math.degrees(math.atan2(y, x)) % 360, math.degrees(math.asin(max(-1.0, min(1.0, z))))


def objects(record: Record) -> list[tuple[str | None, float, float]]:
    """The objects a record is about, as (name, ra, dec): the position it gives, else its Gaia
    sources, else the names that carry coordinates (spec.md §8.4)."""
    if record.position:
        name = record.identifiers[0] if record.identifiers else None
        return [(name, *record.position)]
    found: list[tuple[str | None, float, float]] = []
    for identifier in record.identifiers:
        for release, number in _GAIA.findall(identifier):
            name = f"Gaia {release} {number}"
            if all(f[0] != name for f in found):
                found.append((name, *gaia(int(number))))
    if found:
        return _distinct(found)
    for identifier in record.identifiers:
        if position := named_positions(identifier):
            found.append((identifier.strip(), *position))
    return _distinct(found)


def _distinct(
    found: list[tuple[str | None, float, float]],
) -> list[tuple[str | None, float, float]]:
    """Leave out positions within an arcminute of an earlier one: other names of one object."""
    kept: list[tuple[str | None, float, float]] = []
    for item in found:
        if all(separation(item[1:], k[1:]) >= SAME for k in kept):
            kept.append(item)
    return kept


@dataclass
class _Object:
    name: str | None
    ra: float
    dec: float
    rows: list[int] = field(default_factory=list)
    results: int = 0
    categories: Counter[str] = field(default_factory=Counter)
    catalogues: Counter[str] = field(default_factory=Counter)


class _Sky:
    """Objects, merged when they are less than an arcminute apart."""

    def __init__(self) -> None:
        self.objects: list[_Object] = []
        self._cells: dict[tuple[int, int], list[int]] = {}

    def add(self, name: str | None, ra: float, dec: float) -> _Object:
        cell = (round(ra * 60), round(dec * 60))
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for i in self._cells.get((cell[0] + dx, cell[1] + dy), []):
                    o = self.objects[i]
                    if separation((ra, dec), (o.ra, o.dec)) < SAME:
                        return o
        self._cells.setdefault(cell, []).append(len(self.objects))
        self.objects.append(_Object(name, ra, dec))
        return self.objects[-1]


def files(
    sources: Mapping[str, Source],
    records: Iterable[Record],
    entities: Iterable[crossmatch.Entity],
    end: date,
) -> dict[str, Any]:
    """`sky.json`, for the active astronomy records up to `end`."""
    docs = [
        r for r in records if r.status == "active" and r.field == FIELD and _published(r) <= end
    ]
    by_id = {r.record_id: r for r in docs}

    # Postings of the same work are listed once, under the first (spec §9); a copy may give the
    # position the first lacks.
    first_of: dict[str, str] = {}
    copies: dict[str, list[Record]] = {}
    for entity in entities:
        members = sorted((by_id[i] for i in entity.record_ids if i in by_id), key=crossmatch.posted)
        if entity.kind == "work" and len(members) > 1:
            copies[members[0].record_id] = members[1:]
            first_of.update({r.record_id: members[0].record_id for r in members})

    def top(record: Record) -> Record:
        """The result a follow-up belongs to, or the last follow-up whose parent we lack."""
        seen: set[str] = set()
        while record.kind == "follow_up" and record.parent_id in by_id:
            if record.parent_id in seen:
                break
            seen.add(record.parent_id)
            record = by_id[record.parent_id]
        return by_id.get(first_of.get(record.record_id, record.record_id), record)

    def placed(
        record: Record,
    ) -> tuple[list[tuple[str | None, float, float]], list[tuple[str | None, float, float]]]:
        """Its objects and its batch's, from the first of its postings that has any."""
        for posting in [record, *copies.get(record.record_id, [])]:
            if (found := objects(posting)) or posting.objects:
                names = posting.object_names or [None] * len(posting.objects)
                return found, [
                    (name, *where) for name, where in zip(names, posting.objects, strict=True)
                ]
        return [], []

    keys = [key for key in sources if any(r.source == key for r in docs)]
    sky = _Sky()
    rows: list[list[Any]] = []
    batch: list[tuple[str | None, float, float, str, str]] = []
    of_result: dict[str, list[_Object]] = {}
    row_of: dict[str, int] = {}
    total = 0
    results = naming = 0
    named_by: Counter[str] = Counter()
    categories: list[str] = []
    for record in sorted(docs, key=crossmatch.posted, reverse=True):
        root = top(record)
        if record.record_id in first_of and first_of[record.record_id] != record.record_id:
            continue  # a copy: listed under the first posting
        category = root.subfield or record.subfield
        if record.kind == "result":
            results += 1
            postings = [record, *copies.get(record.record_id, [])]
            found_in = catalogues_named(i for p in postings for i in p.identifiers)
            named_by.update(found_in)
            naming += bool(found_in)
        if category in LEFT_OUT:
            continue
        total += 1
        if root.kind == "result" and root.record_id not in of_result:
            lead, members = placed(root)
            found = []
            for item in lead:
                o = sky.add(*item)
                o.results += 1
                o.categories[category or "None"] += 1
                o.catalogues[catalogue(item[0]) if item[0] else "None"] += 1
                found.append(o)
            of_result[root.record_id] = found
            if members:
                row_of[root.record_id] = -1
                batch.extend((*member, root.record_id, category or "None") for member in members)
        found = of_result.get(root.record_id, [])
        own: list[_Object] = []
        if not found and record.kind == "follow_up" and record.position:
            o = sky.add(record.identifiers[0] if record.identifiers else None, *record.position)
            o.categories[category or "None"] += 1
            own = [o]
        is_root = record.record_id == root.record_id
        if not (found or own or (is_root and root.record_id in row_of)):
            continue
        # A follow-up listed with its result's objects points to its result's row, set below;
        # any other follow-up has -2, and a result -1.
        under = root.record_id if found and not is_root else None
        alone = -2 if record.kind == "follow_up" else -1
        rows.append([record.title, record.url, keys.index(record.source),
                     _published(record).isoformat(), under or alone])  # fmt: skip
        row = len(rows) - 1
        if is_root:
            row_of[root.record_id] = row
        for o in found or own:
            o.rows.append(row)
        if category and category not in categories:
            categories.append(category)

    for row in rows:
        if isinstance(row[4], str):
            row[4] = row_of.get(row[4], -2)

    used = Counter(o.catalogues.most_common(1)[0][0] for o in sky.objects if o.catalogues)
    used.update(catalogue(name) for name, *_ in batch if name)
    named = [c for c, _ in used.most_common() if c not in ("Other", "None")][:CATALOGUES]
    catalogue_list = [*named, "Other", "None"]
    category_list = [*sorted(categories), "None"]  # an order that does not change with the data

    def listed(name: str) -> int:
        return catalogue_list.index(name if name in catalogue_list else "Other")

    def catalogue_of(o: _Object) -> int:
        return listed(o.catalogues.most_common(1)[0][0] if o.catalogues else "None")

    def point(o: _Object) -> list[Any]:
        category = o.categories.most_common(1)[0][0]
        where = [round(o.ra, 4), round(o.dec, 4), *(round(x, 3) for x in galactic(o.ra, o.dec))]
        return [label(o.name), *where, category_list.index(category), catalogue_of(o), o.results,
                sorted(o.rows)]  # fmt: skip

    return {
        "sky.json": {
            "until": end.isoformat(),
            "sources": [{"key": k, "name": sources[k].name} for k in keys],
            "categories": category_list,
            "catalogues": catalogue_list,
            "total": total,
            "placed": len(rows),
            "results": results,
            "naming": naming,
            "named": sorted(named_by.items(), key=lambda item: (-item[1], item[0])),
            "rows": rows,
            "objects": [point(o) for o in sky.objects],
            "batch": [
                [
                    round(ra, 4),
                    round(dec, 4),
                    *(round(x, 3) for x in galactic(ra, dec)),
                    row_of[rid],
                    category_list.index(category),
                    listed(catalogue(name) if name else "None"),
                    label(name),
                ]
                for name, ra, dec, rid, category in batch
            ],
        }
    }
