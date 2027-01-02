"""Match records across sources by identifier, by title and by hand (spec.md §6).

Two kinds of match are kept apart. A *work* is one piece of work listed on several sources,
such as a Hexagon work that aiXiv imported. A *problem* is one problem that several
contributions address, such as Erdős problem 548. Each key a record yields carries one of
these roles, and records are matched only on keys of the same role.
"""

import re
import unicodedata
from collections import defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import asdict, dataclass
from datetime import datetime
from itertools import combinations
from pathlib import Path
from typing import Any, Literal

import polars as pl
import yaml
from rapidfuzz import fuzz

from pipeline.records import Record

Role = Literal["work", "problem"]

# The namespace of each source's own ids, where it differs from the source's key (§6.1).
_OWN_NAMESPACE = {"hexagon": "hex"}

# Sources where an arXiv id names the paper a problem was taken from, not the work itself.
_ARXIV_IS_PROBLEM = {"lefttosolve"}
# Sources where a DOI names the data or the papers a finding used, not the finding itself.
_DOI_IS_MATERIAL = {"earthdex", "pastdex"}

_OEIS = re.compile(r"\bA(\d{6})\b")
# After "problem" or "#", any number. Straight after the name, as in "Erdős 689: …", only
# below 1900, so that years are not read, nor a divisibility such as "Erdős 3 | k".
# Titles may come in TeX, as in "Erd\H{o}s Problem \#125".
_ERDOS = re.compile(
    r"Erd(?:[őöo]|o\u030b|\\H\s*\{?o\}?|\{\\H\s*\{?o\}?\})s"
    r"(?:(?:['’]s?)?\s+(?:problems?\s*(?:\\?#)?|\\?#)\s*(?P<marked>\d+)\b"
    r"|\s+(?P<bare>1[0-8]\d\d|[1-9]\d{0,2})\b(?!\.\d|\s*[|∣]))",
    re.I,
)
_ARXIV = re.compile(r"(?<![\d.])(\d{4}\.\d{4,5})(?:v\d+)?(?!\d)")

# Links to an original, as aiXiv gives them: (pattern, namespace).
_ORIGINALS = (
    (re.compile(r"arxiv\.org/(?:abs|pdf)/(\d{4}\.\d{4,5})", re.I), "arxiv"),
    (re.compile(r"hexagonmath\.org/(?:abs/|pdf/)?(\d{4}\.\d{4,5})", re.I), "hex"),
    (re.compile(r"palomar-registry\.org/entry(?:\.html)?\?id=(PALOMAR-[\d-]+)", re.I), "palomar"),
    (
        re.compile(r"github\.com/openai/math/(?:tree|blob)/[^/]+/preprints/([^/?#]+)", re.I),
        "openaimath",
    ),
    (re.compile(r"(?:doi\.org/|^)(10\.\d{4,9}/[^\s?#]+)", re.I), "doi"),
    (re.compile(r"zenodo\.org/records?/(\d+)", re.I), "zenodo"),
    # A finding's page; the site's other pages (/t/, /u/, …) have a slash in their address.
    (re.compile(r"skydex\.org/([a-z0-9][\w.-]*)/?(?:[?#]|$)", re.I), "skydex"),
    (re.compile(r"earthdex\.org/([a-z0-9][\w.-]*)/?(?:[?#]|$)", re.I), "earthdex"),
    (re.compile(r"pastdex\.org/([a-z0-9][\w.-]*)/?(?:[?#]|$)", re.I), "pastdex"),
)

# Identifiers that name a problem, as the adapters label them.
_PROBLEM_LABELS = {
    "oeis": "oeis",
    "erdős problem": "erdos",
    "erdos problem": "erdos",
    "mathoverflow": "mathoverflow",
    "mathematics stack exchange": "mse",
}

# Sources that list papers: only these are matched by title (§6.2).
PAPER_SOURCES = {"aixiv", "hexagon", "palomar", "openaimath", "clawrxiv", "clawxiv", "proofxiv"}
# Shorter titles, such as "Erdős Problem #254", are too generic to name one work.
MIN_TITLE_WORDS = 6
# Titles this close, but not identical, are proposed for review.
PROPOSAL_SCORE = 90
# Candidates for a proposal are found through the rarest words of a title.
RARE_WORDS = 3
_NUMBER = re.compile(r"\d+")

_PROBLEM_NAMESPACES = {"oeis", "erdos", "mathoverflow", "mse", "arxiv"}

_LABEL_NAMES = {
    "oeis": "OEIS",
    "erdos": "Erdős problem",
    "arxiv": "arXiv",
    "mathoverflow": "MathOverflow",
    "mse": "Mathematics Stack Exchange",
    "doi": "DOI",
}


def _key(namespace: str, value: str) -> str:
    return f"{namespace}:{value.strip().lower()}"


def _original(link: str) -> str | None:
    """Return the work key of a link to an original, if it is one we can read."""
    for pattern, namespace in _ORIGINALS:
        if match := pattern.search(link):
            if namespace == "zenodo":
                return _key("doi", f"10.5281/zenodo.{match.group(1)}")
            return _key(namespace, match.group(1))
    return None


def normal_title(title: str) -> str:
    """Lower case, without TeX commands or punctuation, with single spaces."""
    # "Erdös" and "Erdős", "H⁶" and "H6" read the same.
    title = unicodedata.normalize("NFKD", title)
    title = "".join(c for c in title if not unicodedata.combining(c))
    # TeX keeps its content: "$q$-colorability" reads as "q colorability".
    title = re.sub(r"\\[a-zA-Z]+|[$\\{}^_]", " ", title.lower())
    return " ".join(re.sub(r"[^\w ]+", " ", title).split())


def _title_key(record: Record) -> str | None:
    if record.source not in PAPER_SOURCES:
        return None
    title = normal_title(record.title)
    return f"title:{title}" if len(title.split()) >= MIN_TITLE_WORDS else None


def _own_key(record: Record) -> str:
    """Return the work key of a record's own id at its source."""
    return _key(_OWN_NAMESPACE.get(record.source, record.source), record.source_id)


def keys(record: Record) -> set[tuple[Role, str]]:
    """Return the canonical keys a record yields, each with its role (spec.md §6.1)."""
    found: set[tuple[Role, str]] = set()
    found.add(("work", _own_key(record)))
    if title := _title_key(record):
        found.add(("work", title))
    for identifier in record.identifiers:
        label, _, value = identifier.partition(":")
        label, value = label.strip().lower(), value.strip()
        if not value:
            continue
        if label == "original":
            if key := _original(value):
                found.add(("work", key))
        elif label == "arxiv" and (match := _ARXIV.search(value)):
            role: Role = "problem" if record.source in _ARXIV_IS_PROBLEM else "work"
            found.add((role, _key("arxiv", match.group(1))))
        elif label == "doi" and record.source not in _DOI_IS_MATERIAL:
            found.add(("work", _key("doi", value)))
        elif label in _PROBLEM_LABELS:
            number = _OEIS.search(value) if label == "oeis" else re.search(r"\d+", value)
            if number:
                text = f"a{number.group(1)}" if label == "oeis" else str(int(number.group(0)))
                found.add(("problem", _key(_PROBLEM_LABELS[label], text)))
    for match in _OEIS.finditer(record.title):
        found.add(("problem", _key("oeis", f"a{match.group(1)}")))
    for match in _ERDOS.finditer(record.title):
        number = match["marked"] or match["bare"]
        found.add(("problem", _key("erdos", str(int(number)))))
    return found


@dataclass(frozen=True)
class Override:
    """A decision by a person in `data/overrides.yaml` (spec.md §6.2, §11)."""

    action: Literal["match", "split", "exclude"]
    records: list[str]
    key: str | None = None


def load_overrides(path: Path) -> list[Override]:
    """Read the overrides, or none if the file does not exist yet."""
    if not path.exists():
        return []
    entries: list[Mapping[str, Any]] = yaml.safe_load(path.read_text(encoding="utf-8")) or []
    overrides = []
    for entry in entries:
        if entry["action"] == "exclude":
            # The file is public, so an exclusion says nothing about the item (spec §11).
            if set(entry) != {"action", "records", "date"} or not entry["records"]:
                raise ValueError(f"{path}: an exclusion has record ids and a date, nothing else")
            overrides.append(Override("exclude", list(entry["records"])))
            continue
        if entry["action"] not in ("match", "split") or len(entry["records"]) < 2:
            raise ValueError(f"{path}: each override is a match or a split of two or more records")
        key = entry.get("key")
        overrides.append(Override(entry["action"], list(entry["records"]), key and key.lower()))
    return overrides


@dataclass(frozen=True)
class Entity:
    """One work or one problem found on two or more sources (spec.md §5.2)."""

    kind: Role
    key: str
    aliases: list[str]
    label: str
    field: str
    record_ids: list[str]
    first_record_id: str
    match_rules: list[str]


def _when(record: Record) -> datetime:
    return record.published_at or record.fetched_at


def posted(record: Record) -> tuple[datetime, str]:
    """The order of posting, earliest first (spec §6.3): by full time, not by day, and by
    record id when two times are equal. Everything that says which posting was first uses it."""
    return _when(record), record.record_id


def _label(kind: Role, key: str, first: Record) -> str:
    if kind == "work":
        return first.title
    namespace, _, value = key.partition(":")
    value = value.upper() if namespace == "oeis" else value
    return f"{_LABEL_NAMES.get(namespace, namespace)} {value}"


# A work is named by its original: the source's own id comes before a shared paper id.
_WORK_ORDER = (
    "hex",
    "palomar",
    "openaimath",
    "clawrxiv",
    "clawxiv",
    "skydex",
    "earthdex",
    "pastdex",
    "doi",
    "arxiv",
    "aixiv",
    "override",
    "title",
)


def _work_key(key: str) -> tuple[int, str]:
    namespace = key.split(":")[0]
    order = _WORK_ORDER.index(namespace) if namespace in _WORK_ORDER else len(_WORK_ORDER)
    return order, key


def _rule(kind: Role, record: Record, shared: set[str], forced: set[str]) -> str:
    if record.record_id in forced:
        return "override"
    found = {k.split(":")[0] for role, k in keys(record) if role == kind and k in shared}
    return "exact:" + ",".join(sorted(found))


def _entity(
    kind: Role, key: str, aliases: set[str], members: list[Record], forced: set[str] = frozenset()
) -> Entity:
    members = sorted(members, key=posted)
    first = members[0]
    shared = {key, *aliases}
    return Entity(
        kind=kind,
        key=key,
        # Titles are how a match was made, not names of the work.
        aliases=sorted(a for a in aliases if not a.startswith(("title:", "override:"))),
        label=_label(kind, key, first),
        field=first.field,
        record_ids=[r.record_id for r in members],
        first_record_id=first.record_id,
        match_rules=[_rule(kind, r, shared, forced) for r in members],
    )


def _works(results: list[Record], joined: list[list[str]]) -> Iterable[Entity]:
    """Copies of one work: records joined through any shared work key, as one group.

    `joined` lists records a person matched as one work."""
    holders: dict[str, list[str]] = defaultdict(list)
    for record in results:
        for role, key in keys(record):
            if role == "work":
                holders[key].append(record.record_id)
    known = {r.record_id for r in results}
    forced = set()
    for n, ids in enumerate(joined):
        present = [rid for rid in ids if rid in known]
        holders[f"override:{n}"] = present
        forced.update(present)
    parent = {r.record_id: r.record_id for r in results}

    def find(rid: str) -> str:
        while parent[rid] != rid:
            parent[rid] = parent[parent[rid]]
            rid = parent[rid]
        return rid

    for ids in holders.values():
        for other in ids[1:]:
            parent[find(other)] = find(ids[0])
    groups: dict[str, list[str]] = defaultdict(list)
    for rid in parent:
        groups[find(rid)].append(rid)
    shared_by: dict[str, set[str]] = defaultdict(set)
    for key, ids in holders.items():
        if len(ids) > 1:
            shared_by[find(ids[0])].add(key)
    by_id = {r.record_id: r for r in results}
    for root, ids in groups.items():
        members = [by_id[rid] for rid in ids]
        if len({r.source for r in members}) < 2:
            continue
        # Named by the original's own id when there is one, such as `hex:…` for a Hexagon work.
        own = {k for r in members for role, k in keys(r) if role == "work" and k == _own_key(r)}
        primary = min(shared_by[root] | own, key=_work_key)
        yield _entity("work", primary, shared_by[root] - {primary}, members, forced & set(ids))


def _problems(results: list[Record], added: Mapping[str, list[str]]) -> Iterable[Entity]:
    """One problem per key. A record naming several problems belongs to each of them, so
    distinct problems are never chained together.

    `added` lists records a person matched to a problem, by its key."""
    holders: dict[str, list[Record]] = defaultdict(list)
    for record in results:
        for role, key in keys(record):
            if role == "problem":
                holders[key].append(record)
    by_id = {r.record_id: r for r in results}
    forced: set[str] = set()
    for key, ids in added.items():
        for rid in ids:
            if rid in by_id and by_id[rid] not in holders[key]:
                holders[key].append(by_id[rid])
                forced.add(rid)
    for key, members in holders.items():
        if len({r.source for r in members}) >= 2:
            yield _entity("problem", key, set(), members, forced & {r.record_id for r in members})


def _split(entity: Entity, by_id: Mapping[str, Record], splits: list[Override]) -> Entity | None:
    """Take out of an entity the records a person split from its first listed record."""
    out = {rid for s in splits if s.records[0] in entity.record_ids for rid in s.records[1:]}
    if not out & set(entity.record_ids):
        return entity
    members = [by_id[rid] for rid in entity.record_ids if rid not in out]
    if len({r.source for r in members}) < 2:
        return None
    forced = {
        rid
        for rid, rule in zip(entity.record_ids, entity.match_rules, strict=True)
        if rule == "override"
    }
    shared = {entity.key, *entity.aliases}
    return _entity(entity.kind, entity.key, shared - {entity.key}, members, forced)


def match(records: Iterable[Record], overrides: Iterable[Override] = ()) -> list[Entity]:
    """Return the works and problems found on two or more sources: the crossmatches.

    Only active results are matched. Overrides always win (spec.md §6.2).
    """
    results = [r for r in records if r.kind == "result" and r.status == "active"]
    overrides = list(overrides)
    joined = [o.records for o in overrides if o.action == "match" and not _names_problem(o)]
    added: dict[str, list[str]] = defaultdict(list)
    for o in overrides:
        if o.action == "match" and _names_problem(o):
            added[o.key or ""].extend(o.records)
    entities = [*_works(results, joined), *_problems(results, added)]
    splits = [o for o in overrides if o.action == "split"]
    by_id = {r.record_id: r for r in results}
    kept = [e for e in (_split(e, by_id, splits) for e in entities) if e]
    return sorted(kept, key=lambda e: (e.kind, e.key))


def _names_problem(override: Override) -> bool:
    return bool(override.key) and (override.key or "").split(":")[0] in _PROBLEM_NAMESPACES


def proposals(
    records: Iterable[Record], entities: Iterable[Entity], overrides: Iterable[Override] = ()
) -> pl.DataFrame:
    """Papers on different sources with close but not identical titles, for review.

    Pairs already in one work, or already decided by a person, are left out."""
    papers = [
        r
        for r in records
        if r.kind == "result" and r.status == "active" and _title_key(r) is not None
    ]
    by_id = {r.record_id: r for r in papers}
    together = {
        frozenset(pair)
        for e in entities
        if e.kind == "work"
        for pair in combinations(e.record_ids, 2)
    }
    decided = {frozenset(pair) for o in overrides for pair in combinations(o.records, 2)}
    titles = {r.record_id: normal_title(r.title) for r in papers}
    # A title 90% alike shares the rarest words of this one, so candidates are looked up by
    # those alone; common words such as "the" would make every title a candidate.
    holding: dict[str, list[str]] = defaultdict(list)
    for record in papers:
        for word in set(titles[record.record_id].split()):
            holding[word].append(record.record_id)
    rows = []
    for record in papers:
        title = titles[record.record_id]
        rarest = sorted(set(title.split()), key=lambda w: (len(holding[w]), w))[:RARE_WORDS]
        candidates = {
            other_id
            for word in rarest
            for other_id in holding[word]
            if other_id > record.record_id and by_id[other_id].source != record.source
        }
        for other_id in sorted(candidates):
            other_title = titles[other_id]
            # Titles that differ in a number, such as "rank 4" and "rank 7", are other results.
            if other_title == title or _NUMBER.findall(other_title) != _NUMBER.findall(title):
                continue
            score = fuzz.token_sort_ratio(title, other_title)
            pair = frozenset((record.record_id, other_id))
            if score < PROPOSAL_SCORE or pair in together or pair in decided:
                continue
            other = by_id[other_id]
            rows.append(
                {
                    "record_a": record.record_id,
                    "record_b": other_id,
                    "title_a": record.title,
                    "title_b": other.title,
                    "score": round(score, 1),
                }
            )
    schema = {k: pl.String for k in ("record_a", "record_b", "title_a", "title_b")}
    frame = pl.DataFrame(rows, schema=schema | {"score": pl.Float64})
    return frame.unique().sort(["score", "record_a", "record_b"], descending=[True, False, False])


def to_frame(entities: Iterable[Entity]) -> pl.DataFrame:
    """Return the registry as a table (spec.md §5.3)."""
    rows = [asdict(entity) for entity in entities]
    schema = {
        "kind": pl.String,
        "key": pl.String,
        "aliases": pl.List(pl.String),
        "label": pl.String,
        "field": pl.String,
        "record_ids": pl.List(pl.String),
        "first_record_id": pl.String,
        "match_rules": pl.List(pl.String),
    }
    return pl.DataFrame(rows, schema=schema)
