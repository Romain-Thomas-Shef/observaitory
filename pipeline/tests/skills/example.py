"""A small cache for the agent skill (skills/observaitory), written by the pipeline itself."""

import importlib.util
import json
import shutil
import subprocess
import sys
from collections.abc import Callable, Mapping
from datetime import UTC, datetime
from pathlib import Path
from types import ModuleType
from typing import Any

from pipeline import crossmatch
from pipeline.records import Record
from pipeline.store import load_state, save_run, write_snapshot

REPOSITORY = Path(__file__).resolve().parents[3]
SCRIPTS = REPOSITORY / "skills" / "observaitory" / "scripts"


def load(name: str) -> ModuleType:
    """A module of the skill, by its path. search_index imports obslib by name, as the scripts
    find each other in their folder, so each is registered under its own name."""
    spec = importlib.util.spec_from_file_location(name, SCRIPTS / f"{name}.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


obslib = load("obslib")
search_index = load("search_index")

SOURCES = """
skydex:
  name: Skydex
  adapter: skydex
  field: astronomy
  homepage: https://skydex.org
  enabled: true
lefttosolve:
  name: Left to Solve
  adapter: lefttosolve
  field: mathematics
  homepage: https://lefttosolve.com
  enabled: true
  steps: true
aixiv:
  name: aiXiv
  adapter: aixiv
  field: many
  homepage: https://aixiv.online
  enabled: true
openaimath:
  name: openai/math
  adapter: openai_math
  field: mathematics
  homepage: https://github.com/openai/math
  enabled: false
"""


def utc(day: int, hour: int = 12) -> datetime:
    """A time in January 2026."""
    return datetime(2026, 1, day, hour, tzinfo=UTC)


def record(rid: str, **changes: Any) -> Record:  # noqa: ANN401
    source, _, sid = rid.partition(":")
    values: dict[str, Any] = {
        "record_id": rid,
        "source": source,
        "source_id": sid,
        "url": f"https://example.org/{source}/{sid}",
        "title": sid,
        "field": "mathematics",
        "kind": "result",
        "published_at": utc(1),
        "fetched_at": utc(2),
        "fingerprint": "v1",
    }
    return Record(**(values | changes))


FIRST = [
    record(
        "skydex:hd-1-companion",
        title="A dark companion to HD 1",
        field="astronomy",
        subfield="Binary stars",
        identifiers=["HD 1", "arXiv: 2601.00001"],
        ai_models=["Claude Opus 4.5"],
        position=[10.0, -5.0],
    ),
    record(
        "skydex:hd-1-check",
        title="Radial velocities of HD 1",
        field="astronomy",
        kind="follow_up",
        parent_id="skydex:hd-1-companion",
        published_at=utc(2),
    ),
    record(
        "lefttosolve:erdos-1",
        title="Erdős Problem #1",
        subfield="Erdős problems",
        subjects=["Number Theory"],
        identifiers=["Erdős problem: 1"],
        ai_models=["GPT-5", "Claude Code"],
    ),
    record(
        "lefttosolve:erdos-2-step-1",
        title="Step 1 towards Erdős Problem #2",
        kind="follow_up",
        parent_id="lefttosolve:erdos-2",
        published_at=utc(3),
    ),
    record(
        "lefttosolve:erdos-2-step-2",
        title="Step 2 towards Erdős Problem #2",
        kind="follow_up",
        parent_id="lefttosolve:erdos-2",
        published_at=utc(4),
    ),
    record(
        "aixiv:2601.00002",
        title="The terms of A000045 grow like a power",
        subfield="math.NT",
        identifiers=["original: https://arxiv.org/abs/2601.00001v2"],
        ai_models=["AI, not named"],
        published_at=utc(3),
    ),
    record("aixiv:2601.00003", title="A result withdrawn later", subfield="math.CO"),
    record("aixiv:2601.00004", title="A paper excluded on request", subfield="math.CO"),
]
# What changed later: an edited title, a withdrawal, and a second run on one day.
LATER = {
    "skydex": [
        record(
            "skydex:hd-1-companion",
            title="A dark companion to HD 1, revised",
            field="astronomy",
            subfield="Binary stars",
            identifiers=["HD 1", "arXiv: 2601.00001"],
            ai_models=["Claude Opus 4.5"],
            position=[10.0, -5.0],
            fetched_at=utc(5),
            fingerprint="v2",
        )
    ],
    "aixiv": [
        record(
            "aixiv:2601.00003",
            title="A result withdrawn later",
            subfield="math.CO",
            status="withdrawn",
            withdrawn_at=utc(5),
            fetched_at=utc(5),
        )
    ],
}
# A source no longer shown, last read earlier: it must not hold back the last full day. Its
# paper has the title of an aiXiv one, so the two are one work, found only by title.
DISABLED = [
    record(
        "openaimath:paper-1",
        title="The terms of A000045 grow like a power",
        published_at=utc(2),
    )
]
SECOND_RUN = [
    record(
        "skydex:ngc-2-fade",
        title="A fading source in NGC 2",
        field="astronomy",
        published_at=utc(5),
    )
]


def manifest_of(cache: Path) -> dict[str, Any]:
    """The manifest sync.py would write for these files."""
    files = {}
    for path in sorted(cache.rglob("*")):
        name = path.relative_to(cache).as_posix()
        if path.is_file() and name != obslib.MANIFEST:
            content = path.read_bytes()
            files[name] = {"sha": obslib.git_blob_sha(content), "size": len(content)}
    return {"files": files, "commit": "0" * 40, "synced_at": "2026-01-06T12:00:00+00:00"}


def build_cache(cache: Path) -> Path:
    root = cache / "data"
    by_source: dict[str, list[Record]] = {}
    for r in FIRST:
        by_source.setdefault(r.source, []).append(r)
    for source, records in by_source.items():
        write_snapshot(root, source, records, utc(2))
    for source, records in LATER.items():
        write_snapshot(root, source, records, utc(5))
    write_snapshot(root, "skydex", SECOND_RUN, utc(5, 18))
    for source in by_source:
        save_run(root, source, utc(6, 3))
    write_snapshot(root, "openaimath", DISABLED, utc(2))
    save_run(root, "openaimath", utc(3))
    (root / "overrides.yaml").write_text(
        "- action: exclude\n  records: [aixiv:2601.00004]\n  date: 2026-01-04\n", encoding="utf-8"
    )
    records = [r for key in (*by_source, "openaimath") for r in load_state(root, key).values()]
    entities = crossmatch.match(records, crossmatch.load_overrides(root / "overrides.yaml"))
    (root / "registry").mkdir()
    crossmatch.to_frame(entities).write_parquet(root / "registry" / "entities.parquet")
    (root / "contributors").mkdir()
    (root / "contributors" / "skydex.json").write_text(
        json.dumps({"difference": 0, "days": {"2026-01-01": 1, "2026-01-05": 2}}), encoding="utf-8"
    )
    (cache / "sources.yaml").write_text(SOURCES, encoding="utf-8")
    shutil.copy(REPOSITORY / "ai_models.yaml", cache / "ai_models.yaml")
    (cache / obslib.MANIFEST).write_text(json.dumps(manifest_of(cache)), encoding="utf-8")
    return cache


def run_script(name: str, *args: str, cache: Path | None = None) -> tuple[int, Any]:
    """Run a script of the skill as an agent would, and read its JSON (or its text)."""
    command = [sys.executable, str(SCRIPTS / name), *args]
    if cache is not None:
        command += ["--cache", str(cache)]
    done = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", check=False)
    try:
        return done.returncode, json.loads(done.stdout)
    except ValueError:
        return done.returncode, done.stdout


def fake_github(remote: Path, commit: str = "c" * 40) -> Callable[[str, Mapping[str, str]], bytes]:
    """Answers as GitHub would for the files of `remote`, a folder laid out as the repository."""

    def fetch(url: str, headers: Mapping[str, str]) -> bytes:
        if url.endswith("/commits/main"):
            return commit.encode()
        if url.endswith(f"/git/trees/{commit}:data?recursive=1"):
            tree = [
                {
                    "path": p.relative_to(remote / "data").as_posix(),
                    "type": "blob",
                    "size": p.stat().st_size,
                    "sha": obslib.git_blob_sha(p.read_bytes()),
                }
                for p in sorted((remote / "data").rglob("*"))
                if p.is_file()
            ]
            return json.dumps({"tree": tree, "truncated": False}).encode()
        prefix = f"{obslib.RAW}/{obslib.REPO}/{commit}/"
        if url.startswith(prefix) and (remote / url.removeprefix(prefix)).is_file():
            return (remote / url.removeprefix(prefix)).read_bytes()
        raise AssertionError(f"unexpected request: {url}")

    return fetch
