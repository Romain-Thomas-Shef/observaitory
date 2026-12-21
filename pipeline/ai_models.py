"""Declared AI models and tools: finding them in what sources say, and grouping them.

The list of known names is `ai_models.yaml`, kept by hand (spec.md §7.1). Sources' own words are
stored as declared; grouping happens at build time, so correcting the list corrects the past.
"""

import re
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass
from functools import cache
from pathlib import Path
from typing import Literal

import yaml

CATALOGUE_FILE = Path(__file__).resolve().parent.parent / "ai_models.yaml"
# Stored when a source says AI was used without saying which.
NOT_NAMED = "AI, not named"
# Stored when a source declares an AI that the list does not know. The text itself is not stored,
# as declared fields sometimes name people or accounts too.
OTHER = "Other AI"
MAX_LENGTH = 80  # characters kept of one declared text the list does not know
LONGEST = 2000  # characters read of one declared text
# Items of a declared list: commas, semicolons and plus signs outside brackets.
_LIST = re.compile(r"\s*(?:[,;]|\s\+\s?|\+\s)\s*(?![^()]*\))")
# Beside a known name, a description rather than another name: "reviewer", "for the move to 4.35".
_DESCRIPTION = re.compile(r"^[a-z](?:\D*|\S+(?:\s+\S+){2,})$")
# In free text, a hint that AI was used, without a name.
_AI_HINT = re.compile(r"\b(AI|LLMs?|language models?|AI agents?)\b")
# In free text, a bare family name ("Claude", "Gemini") counts only after one of these…
_CUE_BEFORE = re.compile(r"(\bwith|\bby|\busing|\bvia|\band|&|,|/|\(|:)\s*$", re.I)
# …and not before a capitalised word, which would make it a person's or a telescope's name.
_NAME_AFTER = re.compile(r"^\s*(/|[A-Z][a-z]+\b(?!\s*\d))")


@dataclass(frozen=True)
class Name:
    """One model or tool in the list."""

    name: str
    company: str
    kind: Literal["model", "tool"]
    pattern: re.Pattern[str]
    # "family" for a family name with no version ("Claude", "GPT"), "company" for a company's
    # name alone ("OpenAI"). Either gives way to a more precise name of the same company, and a
    # company's name to its family's.
    generic: Literal["family", "company"] | None
    # For a model whose weights can be downloaded: the page where its maker offers them, and
    # the licence named there (spec.md §7.1). None for a closed model or a tool.
    weights: str | None = None
    licence: str | None = None


@dataclass(frozen=True)
class Catalogue:
    names: list[Name]
    # Declared texts that say nothing about the AI, as patterns matched against the whole text.
    not_stated: re.Pattern[str] | None
    # Declared texts that say an AI was used without naming it ("version not stated").
    not_named: re.Pattern[str] | None = None
    # Software that is not AI, such as Lean or Python: an item naming only these is left out.
    not_ai: re.Pattern[str] | None = None


@dataclass(frozen=True)
class Found:
    """What one declared text names."""

    names: list[Name]
    unknown: bool  # the text names something the list does not know


def load(path: Path = CATALOGUE_FILE) -> Catalogue:
    data = yaml.safe_load(path.read_text())
    names = [
        Name(
            name=name,
            company=company,
            kind=kind,
            pattern=re.compile(rf"(?<![\w.]){entry['match']}(?![\w])", re.I),
            generic=entry.get("generic"),
            weights=entry.get("weights"),
            licence=entry.get("licence"),
        )
        for kind, plural in (("model", "models"), ("tool", "tools"))
        for company, entries in (data.get(plural) or {}).items()
        for name, entry in entries.items()
    ]
    software = data.get("not_ai") or []
    not_ai = (
        re.compile(rf"^(?:(?:{'|'.join(software)})\b[\s\w.()/:-]*?)+$", re.I) if software else None
    )
    return Catalogue(
        names=names,
        not_stated=_whole(data.get("not_stated") or []),
        not_named=_whole(data.get("not_named") or []),
        not_ai=not_ai,
    )


class Reader:
    """Reads what sources declare, keeping only known names, and counts the declared texts it
    does not know, so a person can add them to the list. Those texts are never stored."""

    def __init__(self, catalogue: Catalogue | None = None) -> None:
        self.catalogue = catalogue or default()
        self.unknown: Counter[str] = Counter()

    def fields(self, values: Iterable[object]) -> list[str]:
        """The names in fields that only name the AI, such as a model field."""
        kept: list[str] = []
        unnamed = False
        parts: dict[str, bool] = {}  # each part, and whether it stands beside a known name
        for value in declared(values):
            # Plus signs join names of equal standing, so what they join is never a description.
            beside = " + " not in value and bool(_spans(self.catalogue, value, free=False))
            for part in declared(_LIST.split(value)):
                parts[part] = parts.get(part, True) and beside
        for text, beside in parts.items():
            if _says_nothing(self.catalogue, text):
                continue
            spans = _spans(self.catalogue, text, free=False)
            # "GPT-6 (snapshot not recorded)" still names GPT-6.
            if not spans and self.catalogue.not_named and self.catalogue.not_named.match(text):
                unnamed = True
                continue
            if not spans and self.catalogue.not_ai and self.catalogue.not_ai.match(text):
                continue
            if not spans and beside and _DESCRIPTION.match(text):
                continue
            if not spans:
                self.unknown[text[:MAX_LENGTH]] += 1
            for name in [text[start:end] for start, end, _ in spans] or [OTHER]:
                if name not in kept:
                    kept.append(name)
        return kept or ([NOT_NAMED] if unnamed else [])

    def text(self, text: str) -> list[str]:
        """The names in free text that may also name people."""
        return find_in_text(self.catalogue, text)


def declared(values: Iterable[object]) -> list[str]:
    """Declared texts, cleaned: spaces collapsed, trimmed, once each."""
    kept: list[str] = []
    for value in values:
        text = " ".join(str(value).split())[:LONGEST] if value is not None else ""
        if text and text not in kept:
            kept.append(text)
    return kept


@cache
def default() -> Catalogue:
    """The list in `ai_models.yaml`, read once."""
    return load()


def classify(catalogue: Catalogue, declared: Iterable[str]) -> Found:
    """The models and tools named by what a source declares in a field of its own."""
    names: list[Name] = []
    unknown = False
    for text in declared:
        text = text.strip()
        if not text or _says_nothing(catalogue, text):
            continue
        if text == NOT_NAMED:
            continue
        if text == OTHER:
            unknown = True
            continue
        found = _matches(catalogue, text, free=False)
        unknown |= not found
        names += [n for n in found if n not in names]
    return Found(names=_without_generic(names), unknown=unknown)


def find_in_text(catalogue: Catalogue, text: str) -> list[str]:
    """The names of models and tools in free text that may also name people.

    Only the names in the list are returned, as they are written in the text; nothing else of the
    text is kept. Text that mentions AI without a known name gives `NOT_NAMED`."""
    spans = _spans(catalogue, text, free=True)
    if spans:
        return list(dict.fromkeys(text[start:end] for start, end, _ in spans))
    return [NOT_NAMED] if _AI_HINT.search(text) else []


def _whole(patterns: list[str]) -> re.Pattern[str] | None:
    return re.compile(rf"^(?:{'|'.join(patterns)})$", re.I) if patterns else None


def _says_nothing(catalogue: Catalogue, text: str) -> bool:
    return bool(catalogue.not_stated and catalogue.not_stated.match(text))


def _matches(catalogue: Catalogue, text: str, *, free: bool) -> list[Name]:
    return _without_generic([name for _, _, name in _spans(catalogue, text, free=free)])


def _spans(catalogue: Catalogue, text: str, *, free: bool) -> list[tuple[int, int, Name]]:
    """Every name found, longest first where they overlap: "Claude Code" is not also "Claude"."""
    found: list[tuple[int, int, Name]] = []
    for name in catalogue.names:
        for match in name.pattern.finditer(text):
            if free and name.generic and not _in_context(text, match.start(), match.end()):
                continue
            found.append((match.start(), match.end(), name))
    found.sort(key=lambda span: (span[0], span[0] - span[1]))
    kept: list[tuple[int, int, Name]] = []
    for start, end, name in found:
        if any(s <= start and end <= e and (s, e) != (start, end) for s, e, _ in found):
            continue
        if any((s, e) == (start, end) for s, e, _ in kept):
            continue
        kept.append((start, end, name))
    return kept


def _in_context(text: str, start: int, end: int) -> bool:
    return bool(_CUE_BEFORE.search(text[:start])) and not _NAME_AFTER.match(text[end:])


def _without_generic(names: list[Name]) -> list[Name]:
    """Drop a generic name when a more precise one of its company is there."""
    precise = {n.company for n in names if not n.generic}
    family = {n.company for n in names if n.generic == "family"}
    return [
        n
        for n in names
        if not (n.generic and n.company in precise)
        and not (n.generic == "company" and n.company in family)
    ]
