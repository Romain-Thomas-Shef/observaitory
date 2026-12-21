"""The file of the "Open-weight models" observation (spec.md §8.4): by week, the contributions
that name a model whose weights can be downloaded, alone or beside closed models.

A model is open when `ai_models.yaml` gives the page of its weights (spec.md §7.1). Like "Which
model, over time", every source is added together.
"""

from collections import Counter
from collections.abc import Iterable, Mapping
from datetime import date, timedelta
from typing import Any

from pipeline import ai_models
from pipeline.ai_weeks import MIN, _monday
from pipeline.build import _published
from pipeline.config import Source
from pipeline.records import Record


def files(
    sources: Mapping[str, Source],
    records: Iterable[Record],
    end: date,
    catalogue: ai_models.Catalogue,
) -> dict[str, Any]:
    """`open.json`, for the active records up to `end`."""
    # By week: contributions naming a model, those naming open models only, and those naming
    # open models beside closed ones.
    weeks: dict[date, list[int]] = {}
    by_source: dict[str, list[int]] = {}
    by_model: Counter[str] = Counter()
    for record in records:
        if record.status != "active" or _published(record) > end:
            continue
        found = ai_models.classify(catalogue, record.ai_models or [])
        models = {n.name: n for n in found.names if n.kind == "model"}.values()
        if not models:
            continue
        open_ = [n for n in models if n.weights]
        kind = 0 if not open_ else 1 if len(open_) == len(models) else 2
        for row in (
            weeks.setdefault(_monday(_published(record)), [0, 0, 0]),
            by_source.setdefault(record.source, [0, 0, 0]),
        ):
            row[0] += 1
            if kind:
                row[kind] += 1
        by_model.update(n.name for n in open_)
    enough = [w for w, row in weeks.items() if row[0] >= MIN]
    if not enough:
        return {"open.json": {"until": end.isoformat(), "weeks": [], "all": []}}
    mondays = []
    week = min(enough)
    while week <= _monday(end):
        mondays.append(week)
        week += timedelta(days=7)
    open_models = [n for n in catalogue.names if n.kind == "model" and n.weights]
    return {
        "open.json": {
            "until": end.isoformat(),
            "min": MIN,
            "weeks": [w.isoformat() for w in mondays],
            "all": [weeks.get(w, [0, 0, 0]) for w in mondays],
            "sources": [
                {"key": k, "name": sources[k].name, "counts": by_source[k]}
                for k in sources
                if by_source.get(k, [0, 0, 0])[1] + by_source.get(k, [0, 0, 0])[2]
            ],
            "models": sorted(
                (
                    {
                        "name": n.name,
                        "company": n.company,
                        "contributions": by_model[n.name],
                        "weights": n.weights,
                        "licence": n.licence,
                    }
                    for n in open_models
                ),
                key=lambda m: (-m["contributions"], m["name"]),
            ),
        }
    }
