"""Shared helpers of the observAItory agent skill: read-only, on the user's computer.

They follow the pipeline's rules (spec.md §14) without importing it, so that the skill's folder
works alone: rebuild each source's state from its snapshots (`pipeline/store.py`), count
contributions (`pipeline/build.py`), read identifiers (`pipeline/crossmatch.py`), words
(`pipeline/search.py`) and declared AI (`pipeline/ai_models.py`). The tests in
`pipeline/tests/skills/` compare each rule with the pipeline's own.

Only the standard library is needed to import it; Polars and PyYAML are imported when first used.
"""

from __future__ import annotations

import gzip
import hashlib
import io
import json
import os
import re
import sys
import tempfile
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable, Iterable, Mapping
from datetime import UTC, date, datetime, timedelta
from email.message import Message
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import IO, TYPE_CHECKING, Any

if TYPE_CHECKING:
    import polars as pl

REPO = "Romain-Thomas-Shef/observaitory"
API = "https://api.github.com"
RAW = "https://raw.githubusercontent.com"
SITE = "https://observaitory.org"
# Not the pipeline's observaitory-bot: this runs on a user's computer, not in Actions.
USER_AGENT = f"observaitory-skill (+https://github.com/{REPO})"
CREDIT = (
    f"Data: observAItory (observaitory.org; https://github.com/{REPO}), CC BY 4.0, subject to "
    "each platform's own terms; Left to Solve records CC BY-SA 4.0. Each record links to its "
    "page on its platform."
)

# Files read with the snapshots. Those under data/ come with the listing of data/; the two at
# the root of the repository are fetched by name, from the same commit.
ROOT_FILES = ("sources.yaml", "ai_models.yaml")
DATA_FILES = ("data/runs.json", "data/overrides.yaml", "data/registry/entities.parquet")
EXTRA_PREFIX = "data/contributors/"
SNAPSHOT_PREFIX = "data/snapshots/"
MANIFEST = "manifest.json"
MAX_WAIT = 120  # seconds: a longer Retry-After is not waited for (spec.md §10)

COUNTED = ("result", "follow_up")
NOT_NAMED = "AI, not named"
OTHER = "Other AI"

Row = dict[str, Any]
Fetcher = Callable[[str, Mapping[str, str]], bytes]


class ObsError(Exception):
    """A failure reported to the user, with exit code 1."""


class NotFound(ObsError):
    """The server has no such file (HTTP 404)."""


def log(message: str) -> None:
    print(message, file=sys.stderr)


def cache_dir(given: str | None = None) -> Path:
    """The cache folder: --cache, else $OBSERVAITORY_CACHE, else the user's cache folder."""
    if given:
        return Path(given).expanduser()
    if env := os.environ.get("OBSERVAITORY_CACHE"):
        return Path(env).expanduser()
    base = os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache"
    return Path(base) / "observaitory"


# --- HTTP


class _HttpsOnly(urllib.request.HTTPRedirectHandler):
    """Follow redirects to https:// addresses only."""

    def redirect_request(
        self,
        req: urllib.request.Request,
        fp: IO[bytes],
        code: int,
        msg: str,
        headers: Message,
        newurl: str,
    ) -> urllib.request.Request | None:
        if not newurl.startswith("https://"):
            raise ObsError(f"refusing a redirect to {newurl}")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


_OPENER = urllib.request.build_opener(_HttpsOnly)


def _urlopen(url: str, headers: Mapping[str, str]) -> bytes:
    plain = {k: v for k, v in headers.items() if k != "Authorization"}
    request = urllib.request.Request(url, headers=plain)
    if "Authorization" in headers:
        # Not sent on if the server redirects elsewhere, unlike the other headers.
        request.add_unredirected_header("Authorization", headers["Authorization"])
    with _OPENER.open(request, timeout=60) as response:
        body = response.read()
        return gzip.decompress(body) if response.headers.get("Content-Encoding") == "gzip" else body


def _retry_after(value: str | None) -> float | None:
    if not value:
        return None
    if value.strip().isdigit():
        return float(value)
    try:
        return max(0.0, (parsedate_to_datetime(value) - datetime.now(UTC)).total_seconds())
    except (TypeError, ValueError):
        return None


def http_get(url: str, accept: str | None = None, fetch: Fetcher | None = None) -> bytes:
    """GET a URL politely: https only, our User-Agent, GH_TOKEN only for the GitHub API (never
    printed), Retry-After honoured up to two minutes, a few tries on server errors."""
    if not url.startswith("https://"):
        raise ObsError(f"refusing a URL that is not https: {url}")
    headers = {"User-Agent": USER_AGENT, "Accept-Encoding": "gzip"}
    if accept:
        headers["Accept"] = accept
    token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
    if token and url.startswith(API + "/"):
        headers["Authorization"] = f"Bearer {token}"
    for attempt in range(4):
        try:
            return (fetch or _urlopen)(url, headers)
        except urllib.error.HTTPError as error:
            asked = error.headers or {}
            wait = _retry_after(asked.get("Retry-After"))
            if error.code == 404:
                raise NotFound(f"not found: {url}") from None
            limited = error.code == 429 or (
                error.code == 403
                and (wait is not None or asked.get("X-RateLimit-Remaining") == "0")
            )
            if limited:
                if wait is None or wait > MAX_WAIT:
                    host = url.split("/")[2]
                    raise ObsError(f"{host} asks to wait; try later, or set GH_TOKEN") from None
                log(f"waiting {wait:.0f} s, as asked")
                time.sleep(wait)
                continue
            if error.code >= 500 and attempt < 3:
                time.sleep(2**attempt)
                continue
            raise ObsError(f"HTTP {error.code} for {url}") from None
        except (urllib.error.URLError, TimeoutError, ConnectionError) as error:
            if attempt < 3:
                time.sleep(2**attempt)
                continue
            raise ObsError(f"cannot reach {url}: {error}") from None
    raise ObsError(f"giving up on {url}")


# --- the cache


def git_blob_sha(content: bytes) -> str:
    """The git hash of a file's content, to check a download against the listing."""
    return hashlib.sha1(b"blob %d\0" % len(content) + content).hexdigest()


def head_commit(ref: str = "main", fetch: Fetcher | None = None) -> str:
    """The commit of a branch or tag (one request to the GitHub API); a commit hash as is."""
    if re.fullmatch(r"[0-9a-f]{40}", ref):
        return ref
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._/-]*", ref) or ".." in ref:
        raise ObsError(f"not a branch, tag or commit: {ref!r}")
    quoted = urllib.parse.quote(ref, safe="/")
    try:
        body = http_get(f"{API}/repos/{REPO}/commits/{quoted}", "application/vnd.github.sha", fetch)
    except NotFound:
        raise ObsError(f"no branch, tag or commit {ref!r}") from None
    sha = body.decode().strip()
    if not re.fullmatch(r"[0-9a-f]{40}", sha):
        raise ObsError(f"unexpected answer from GitHub for {ref!r}")
    return sha


def list_data(commit: str, fetch: Fetcher | None = None) -> list[Row]:
    """Every file under data/ at a commit, with its size and git hash (one request)."""
    body = http_get(f"{API}/repos/{REPO}/git/trees/{commit}:data?recursive=1", None, fetch)
    try:
        tree = json.loads(body)
        if tree.get("truncated"):
            raise ObsError("GitHub cut the listing of data/ short; the skill needs an update")
        return [
            {"path": "data/" + item["path"], "size": int(item["size"]), "sha": str(item["sha"])}
            for item in tree["tree"]
            if item["type"] == "blob"
        ]
    except (ValueError, KeyError, TypeError, AttributeError):
        raise ObsError("unexpected answer from GitHub for the listing of data/") from None


_SAFE_PATH = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.-]*(?:/[A-Za-z0-9_][A-Za-z0-9_.-]*)*")


def safe_path(cache: Path, path: str) -> Path:
    """`cache / path`, refusing a path from a listing that could leave the cache."""
    if not _SAFE_PATH.fullmatch(path) or any(part in (".", "..") for part in path.split("/")):
        raise ObsError(f"refusing an unsafe file name from the listing: {path!r}")
    return cache / path


def parse_snapshot(path: str) -> tuple[date, str, int] | None:
    """(day, source, run) of data/snapshots/<day>/<source>[.<run>].parquet, or None. The
    first run of a day has no number (`store._snapshot_files`)."""
    match = re.fullmatch(r"(?:.*/)?snapshots/(\d{4}-\d{2}-\d{2})/([^/]+)\.parquet", path)
    if not match:
        return None
    source, _, run = match.group(2).partition(".")
    if run and not run.isdigit():
        return None
    return date.fromisoformat(match.group(1)), source, int(run or 1)


def write_file(dest: Path, content: bytes) -> None:
    """Write a file whole: aside, then renamed, so no reader or other run sees half of it."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    handle, partial = tempfile.mkstemp(dir=dest.parent, prefix=f".{dest.name}.", suffix=".part")
    try:
        with os.fdopen(handle, "wb") as out:
            out.write(content)
        os.chmod(partial, 0o644)  # mkstemp makes it readable by its owner only
        os.replace(partial, dest)
    except BaseException:
        Path(partial).unlink(missing_ok=True)
        raise


def load_manifest(cache: Path, damaged_ok: bool = False) -> Row:
    """What the cache holds. A damaged manifest is an error, except for a sync, which reads it
    as empty and then recognises the files already there by their git hash."""
    path = cache / MANIFEST
    if not path.exists():
        return {"files": {}}
    try:
        manifest = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(manifest, dict) or not isinstance(manifest.get("files"), dict):
            raise ValueError
        return manifest
    except (ValueError, UnicodeDecodeError):
        if damaged_ok:
            log(f"warning: {path} is damaged; it is made again")
            return {"files": {}}
        raise ObsError(f"{path} is damaged; run sync.py again") from None


def _save_manifest(cache: Path, manifest: Row) -> None:
    write_file(cache / MANIFEST, (json.dumps(manifest, indent=1, sort_keys=True) + "\n").encode())


def _held(cache: Path, item: Row, have: Row | None) -> bool:
    """Whether the cache holds this exact file: trusted from the manifest when the hash and size
    agree, otherwise a file of the right size is hashed."""
    path = cache / item["path"]
    if not path.is_file() or path.stat().st_size != item["size"]:
        return False
    return (have or {}).get("sha") == item["sha"] or git_blob_sha(path.read_bytes()) == item["sha"]


def _wanted(path: str, extras: bool) -> bool:
    if path.startswith(SNAPSHOT_PREFIX):
        return parse_snapshot(path) is not None
    if path.startswith(EXTRA_PREFIX):
        return extras
    return path in DATA_FILES


def sync(
    cache: Path,
    ref: str = "main",
    extras: bool = False,
    dry_run: bool = False,
    fetch: Fetcher | None = None,
) -> Row:
    """Bring the cache up to date with the repository at `ref`, every source at once, so that
    all the files are of one commit. Two requests to the GitHub API; the files come from
    raw.githubusercontent.com, and those under data/ are checked against their git hash."""
    commit = head_commit(ref, fetch)
    listing = list_data(commit, fetch)
    manifest = load_manifest(cache, damaged_ok=True)
    held: Row = manifest["files"]
    found = {p[1] for item in listing if (p := parse_snapshot(item["path"]))}
    plan, adopted = [], False
    for item in listing:
        if not _wanted(item["path"], extras):
            continue
        safe_path(cache, item["path"])
        if not _held(cache, item, held.get(item["path"])):
            plan.append(item)
        elif held.get(item["path"], {}).get("sha") != item["sha"]:
            held[item["path"]] = {"sha": item["sha"], "size": item["size"]}
            adopted = True
    report: Row = {
        "status": "success",
        "commit": commit,
        "ref": ref,
        "cache": str(cache),
        "to_download": len(plan),
        "bytes_to_download": sum(item["size"] for item in plan),
        "dry_run": dry_run,
    }
    if dry_run:
        return report | {"files": [item["path"] for item in plan]}
    downloaded = 0
    try:
        for item in plan:
            content = http_get(f"{RAW}/{REPO}/{commit}/{item['path']}", None, fetch)
            if git_blob_sha(content) != item["sha"]:
                raise ObsError(f"{item['path']} does not match its git hash; not written")
            write_file(safe_path(cache, item["path"]), content)
            held[item["path"]] = {"sha": item["sha"], "size": item["size"]}
            downloaded += len(content)
    finally:
        # Keep what was fetched, so an interrupted sync does not fetch it again.
        if downloaded or adopted:
            _save_manifest(cache, manifest)
    for path in ROOT_FILES:
        content = http_get(f"{RAW}/{REPO}/{commit}/{path}", None, fetch)
        write_file(cache / path, content)
        held[path] = {"sha": git_blob_sha(content), "size": len(content)}
    manifest.update(commit=commit, ref=ref, synced_at=datetime.now(UTC).isoformat())
    _save_manifest(cache, manifest)
    return report | {
        "downloaded_files": len(plan),
        "downloaded_bytes": downloaded,
        "sources": sorted(found),
        "cache_bytes": cache_size(cache),
    }


def cache_size(cache: Path) -> int:
    return sum(p.stat().st_size for p in cache.rglob("*") if p.is_file()) if cache.exists() else 0


def require_cache(cache: Path) -> Row:
    manifest = load_manifest(cache)
    if not manifest["files"]:
        raise ObsError(f"no data in {cache}; run sync.py first")
    return manifest


def synced_sources(manifest: Row) -> list[str]:
    return sorted({p[1] for path in manifest["files"] if (p := parse_snapshot(path))})


# --- the lists


def load_yaml(path: Path) -> Any:  # noqa: ANN401 (whatever the file holds)
    try:
        import yaml
    except ImportError as error:
        raise ObsError(f"PyYAML is needed ({error}); run the script with `uv run`") from None
    if not path.exists():
        return None
    try:
        return yaml.safe_load(path.read_text(encoding="utf-8"))
    except (yaml.YAMLError, UnicodeDecodeError):
        raise ObsError(f"{path} is damaged; run sync.py again") from None


def load_sources(cache: Path) -> dict[str, Row]:
    """sources.yaml: each source with its name, field, whether it is enabled, and so on."""
    data = load_yaml(cache / "sources.yaml") or {}
    return {key: dict(value, key=key) for key, value in data.items() if isinstance(value, dict)}


def enabled_sources(cache: Path, include_disabled: bool = False) -> list[str]:
    """Sources in the order of sources.yaml; disabled ones, not shown on the site, if asked."""
    return [k for k, s in load_sources(cache).items() if include_disabled or s.get("enabled", True)]


def load_runs(cache: Path) -> dict[str, datetime]:
    """The time of each source's last successful run (`store.load_runs`)."""
    path = cache / "data" / "runs.json"
    if not path.exists():
        return {}
    try:
        runs = json.loads(path.read_text(encoding="utf-8"))
        return {key: datetime.fromisoformat(value) for key, value in runs.items()}
    except (ValueError, AttributeError, TypeError, UnicodeDecodeError):
        raise ObsError(f"{path} is damaged; run sync.py again") from None


def excluded(cache: Path) -> set[str]:
    """The records left out on request, by id (spec.md §11)."""
    entries = load_yaml(cache / "data" / "overrides.yaml") or []
    return {rid for e in entries if e.get("action") == "exclude" for rid in e.get("records", [])}


def last_full_day(runs: Mapping[str, datetime], keys: Iterable[str]) -> date | None:
    """The last day every run covers (`build.last_full_day`): the day of a run is not over."""
    days = [day_of(runs[k]) for k in keys if k in runs]
    return min(days) - timedelta(days=1) if days else None


# --- records


def schema() -> pl.Schema:
    """The columns of a snapshot, as `pipeline/records.py` writes them."""
    import polars as pl

    utc = pl.Datetime("us", "UTC")
    text, texts = pl.String, pl.List(pl.String)
    return pl.Schema(
        {
            "record_id": text,
            "source": text,
            "source_id": text,
            "url": text,
            "title": text,
            "field": text,
            "subfield": text,
            "subjects": texts,
            "kind": text,
            "parent_id": text,
            "batch_size": pl.Int64,
            "identifiers": texts,
            "ai_models": texts,
            "position": pl.List(pl.Float64),
            "objects": pl.List(pl.List(pl.Float64)),
            "object_names": texts,
            "published_at": utc,
            "fetched_at": utc,
            "fingerprint": text,
            "status": text,
            "withdrawn_at": utc,
        }
    )


def read_snapshot(path: Path) -> pl.DataFrame:
    """One snapshot, with every column: a column added later reads as empty (spec.md §5.4)."""
    try:
        import polars as pl
    except ImportError as error:
        raise ObsError(f"Polars is needed ({error}); run the script with `uv run`") from None
    columns = schema()
    try:
        frame = pl.read_parquet(path)
    except (OSError, pl.exceptions.PolarsError) as error:
        raise ObsError(f"cannot read {path} ({error}); delete it and run sync.py") from None
    missing = [name for name in columns if name not in frame.columns]
    frame = frame.with_columns(pl.lit(None, dtype=columns[name]).alias(name) for name in missing)
    return frame.with_columns(pl.col("objects", "object_names").fill_null([])).select(
        pl.col(name).cast(dtype) for name, dtype in columns.items()
    )


def _rows(frame: pl.DataFrame) -> list[Row]:
    """The rows as dicts, with times in UTC. They are read without a time zone and given UTC
    here, so that no time zone database is needed (Windows has none)."""
    import polars as pl

    naive = frame.with_columns(pl.col(pl.Datetime).dt.replace_time_zone(None))
    rows = naive.to_dicts()
    for row in rows:
        for name in ("published_at", "fetched_at", "withdrawn_at"):
            if row[name] is not None:
                row[name] = row[name].replace(tzinfo=UTC)
        row["identifiers"] = row["identifiers"] or []
    return rows


def load_state(cache: Path, source: str, manifest: Row) -> dict[str, Row]:
    """A source as it is now (`store.load_state`): its snapshots applied in order, the last row
    of each record winning; withdrawn and removed records kept, excluded ones left out."""
    import polars as pl

    found = sorted(
        (p[0], p[2], cache / path)
        for path in manifest["files"]
        if (p := parse_snapshot(path)) and p[1] == source
    )
    if not found:
        return {}
    if missing := [path for _, _, path in found if not path.exists()]:
        raise ObsError(f"{missing[0]} is missing from the cache; run sync.py again")
    frame = pl.concat([read_snapshot(path) for _, _, path in found])
    frame = frame.unique("record_id", keep="last", maintain_order=True)
    frame = frame.filter(~pl.col("record_id").is_in(sorted(excluded(cache))))
    return {row["record_id"]: row for row in _rows(frame)}


def load_entities(cache: Path) -> list[Row]:
    """The works and problems found on two sources or more (data/registry/entities.parquet):
    each with its kind, key, aliases, label and record ids, as matched at the last run."""
    import polars as pl

    path = cache / "data" / "registry" / "entities.parquet"
    if not path.exists():
        return []
    try:
        return pl.read_parquet(path).to_dicts()
    except (OSError, pl.exceptions.PolarsError) as error:
        raise ObsError(f"cannot read {path} ({error}); delete it and run sync.py") from None


def entity_records(entities: Iterable[Row], key: str) -> set[str]:
    """The records of every work or problem that a canonical key names, by its key or an
    alias, as the search finds them (spec.md §9)."""
    return {rid for e in entities if key in (e["key"], *e["aliases"]) for rid in e["record_ids"]}


def day_of(time: datetime) -> date:
    return time.astimezone(UTC).date()


def published_day(record: Row) -> date:
    """The day a record counts from: published_at, else when it was first fetched."""
    return day_of(record["published_at"] or record["fetched_at"])


def counts_on(record: Row, day: date) -> bool:
    """Whether a record is in the total at the end of `day` (`build._counts_on`, §5.1)."""
    if record["kind"] not in COUNTED:
        return False
    ended = record["withdrawn_at"] is not None and day_of(record["withdrawn_at"]) <= day
    return published_day(record) <= day and not ended


# --- identifiers (spec.md §6.1, `crossmatch.keys` without the title keys)

_OWN_NAMESPACE = {"hexagon": "hex"}
_ARXIV_IS_PROBLEM = {"lefttosolve"}
_OEIS = re.compile(r"\bA(\d{6})\b")
_ERDOS = re.compile(
    r"Erd(?:[őöo]|o\u030b|\\H\s*\{?o\}?|\{\\H\s*\{?o\}?\})s"
    r"(?:(?:['’]s?)?\s+(?:problems?\s*(?:\\?#)?|\\?#)\s*(?P<marked>\d+)\b"
    r"|\s+(?P<bare>1[0-8]\d\d|[1-9]\d{0,2})\b(?!\.\d|\s*[|∣]))",
    re.I,
)
_ARXIV = re.compile(r"(?<![\d.])(\d{4}\.\d{4,5})(?:v\d+)?(?!\d)")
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
    (re.compile(r"skydex\.org/([a-z0-9][\w.-]*)/?(?:[?#]|$)", re.I), "skydex"),
)
_PROBLEM_LABELS = {
    "oeis": "oeis",
    "erdős problem": "erdos",
    "erdos problem": "erdos",
    "mathoverflow": "mathoverflow",
    "mathematics stack exchange": "mse",
}


def _key(namespace: str, value: str) -> str:
    return f"{namespace}:{value.strip().lower()}"


def own_key(record: Row) -> str:
    return _key(_OWN_NAMESPACE.get(record["source"], record["source"]), record["source_id"])


def canonical_keys(record: Row) -> set[tuple[str, str]]:
    """The (role, key) pairs of a record: its own id, its identifiers, and the OEIS and Erdős
    numbers in its title."""
    found = {("work", own_key(record))}
    for identifier in record["identifiers"] or []:
        label, _, value = identifier.partition(":")
        label, value = label.strip().lower(), value.strip()
        if not value:
            continue
        if label == "original":
            for pattern, namespace in _ORIGINALS:
                if match := pattern.search(value):
                    if namespace == "zenodo":
                        found.add(("work", _key("doi", f"10.5281/zenodo.{match.group(1)}")))
                    else:
                        found.add(("work", _key(namespace, match.group(1))))
                    break
        elif label == "arxiv" and (match := _ARXIV.search(value)):
            role = "problem" if record["source"] in _ARXIV_IS_PROBLEM else "work"
            found.add((role, _key("arxiv", match.group(1))))
        elif label == "doi":
            found.add(("work", _key("doi", value)))
        elif label in _PROBLEM_LABELS:
            number = _OEIS.search(value) if label == "oeis" else re.search(r"\d+", value)
            if number:
                text = f"a{number.group(1)}" if label == "oeis" else str(int(number.group(0)))
                found.add(("problem", _key(_PROBLEM_LABELS[label], text)))
    for match in _OEIS.finditer(record["title"] or ""):
        found.add(("problem", _key("oeis", f"a{match.group(1)}")))
    for match in _ERDOS.finditer(record["title"] or ""):
        found.add(("problem", _key("erdos", str(int(match["marked"] or match["bare"])))))
    return found


# A query read as an identifier, as the search page reads it (site/src/lib/search.ts).
_NUMBERED = ("hex", "aixiv", "clawrxiv")
_OWN_IDS = (
    (re.compile(r"^clawxiv\.\d{4}\.\d{4,5}$"), "clawxiv"),
    (re.compile(r"^ask-\d{4}\.\d{4,5}$"), "askully"),
    (re.compile(r"^palomar-\d{4}-\d{2}-\d{2}-\d+$"), "palomar"),
    (re.compile(r"^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$"), "proofxiv"),
)
NAMESPACES = (
    "aixiv", "arxiv", "askully", "clawrxiv", "clawxiv", "doi", "erdos", "hex",
    "lefttosolve", "mathoverflow", "mse", "oeis", "openaimath", "palomar", "proofxiv", "skydex",
)  # fmt: skip


def query_identifier(query: str, namespaces: Iterable[str] = NAMESPACES) -> str | None:
    """The canonical key a query names, or None: A393858, erdos 548, a DOI, 2611.11645,
    ASK-2612.00020, hex:2612.00231…"""
    q = re.sub(r"^https?://(dx\.)?doi\.org/", "", query.strip(), flags=re.I)
    if m := re.fullmatch(r"(?:oeis[:\s]*)?a(\d{6})", q, re.I):
        return f"oeis:a{m[1]}"
    if m := re.fullmatch(r"erd[oő]s(?:\s*problems?)?\s*[:#]?\s*(\d+)", q, re.I):
        return f"erdos:{int(m[1])}"
    if m := re.fullmatch(r"(?:doi[:\s]*)?(10\.\d{4,9}/\S+)", q, re.I):
        return f"doi:{m[1].lower()}"
    if m := re.fullmatch(r"(?:arxiv[:\s]*)?(\d{4}\.\d{4,5})(?:v\d+)?", q, re.I):
        return f"arxiv:{m[1]}"
    for form, namespace in _OWN_IDS:
        if form.match(q.lower()):
            return f"{namespace}:{q.lower()}"
    m = re.fullmatch(r"([a-z]+):\s*(\d{4}\.\d{4,5})(?:v\d+)?", q, re.I)
    if m and m[1].lower() in _NUMBERED:
        return f"{m[1].lower()}:{m[2]}"
    m = re.fullmatch(r"([a-z]+):(\S+)", q, re.I)
    if m and m[1].lower() in set(namespaces):
        return f"{m[1].lower()}:{m[2].lower()}"
    return None


# --- words (spec.md §9, `pipeline/search.py`)

STOP_WORDS = sorted(
    "a an and are as at be by for from in into is it its of on or that the this to via with".split()
)
LETTERS = {"ß": "ss", "æ": "ae", "œ": "oe", "ø": "o", "ł": "l", "đ": "d", "ð": "d", "þ": "th"}
_WORD = re.compile(r"[^\W_]+")


def fold(text: str, letters: Mapping[str, str] = LETTERS) -> str:
    """Lower case, with accents removed: "Erdős" becomes "erdos"."""
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c)).lower()
    return "".join(letters.get(c, c) for c in text)


def words(
    text: str, stop: Iterable[str] = STOP_WORDS, letters: Mapping[str, str] = LETTERS
) -> list[str]:
    """The words that are searched: two characters or more, not a stop word."""
    left_out = set(stop)
    return [w for w in _WORD.findall(fold(text, letters)) if len(w) > 1 and w not in left_out]


def record_words(record: Row) -> set[str]:
    """The words the search finds a record by: its title, category and declared AI."""
    text = [record["title"] or "", record["subfield"] or ""]
    text += [m for m in record["ai_models"] or [] if m not in (NOT_NAMED, OTHER)]
    return set(words(" ".join(text)))


def matches_words(found: set[str], query: Iterable[str]) -> bool:
    """Every word of the query starts a word of the record; there is no typo tolerance."""
    return all(any(w.startswith(q) for w in found) for q in query)


# --- declared AI (spec.md §7.1, `ai_models.classify`)


class Catalogue:
    """ai_models.yaml, read as `ai_models.load` does, for fields that only name the AI."""

    def __init__(self, data: Mapping[str, Any]) -> None:
        self.names: list[Row] = [
            {
                "name": name,
                "company": company,
                "kind": kind,
                "generic": entry.get("generic"),
                "open_weights": bool(entry.get("weights")),
                "pattern": re.compile(rf"(?<![\w.]){entry['match']}(?![\w])", re.I),
            }
            for kind, plural in (("model", "models"), ("tool", "tools"))
            for company, entries in (data.get(plural) or {}).items()
            for name, entry in (entries or {}).items()
        ]
        stated = data.get("not_stated") or []
        self.not_stated = re.compile(rf"^(?:{'|'.join(stated)})$", re.I) if stated else None

    @classmethod
    def load(cls, cache: Path) -> Catalogue:
        data = load_yaml(cache / "ai_models.yaml")
        if not data:
            raise ObsError("ai_models.yaml is not in the cache; run sync.py again")
        return cls(data)

    def classify(self, declared: Iterable[str]) -> Row:
        """{"names": [{name, company, kind, open_weights}], "unknown": bool}"""
        names: list[Row] = []
        unknown = False
        for raw in declared:
            text = raw.strip()
            if not text or (self.not_stated and self.not_stated.match(text)):
                continue
            if text in (NOT_NAMED, OTHER):
                unknown |= text == OTHER
                continue
            found = _without_generic(self._spans(text))
            unknown |= not found
            names += [n for n in found if n not in names]
        public = ("name", "company", "kind", "open_weights")
        shown = [{k: n[k] for k in public} for n in _without_generic(names)]
        return {"names": shown, "unknown": unknown}

    def _spans(self, text: str) -> list[Row]:
        """Every name found, the longest where they overlap: "Claude Code" is not also "Claude"."""
        found = [
            (match.start(), match.end(), name)
            for name in self.names
            for match in name["pattern"].finditer(text)
        ]
        found.sort(key=lambda span: (span[0], span[0] - span[1]))
        kept: list[tuple[int, int, Row]] = []
        for start, end, name in found:
            if any(s <= start and end <= e and (s, e) != (start, end) for s, e, _ in found):
                continue
            if any((s, e) == (start, end) for s, e, _ in kept):
                continue
            kept.append((start, end, name))
        return [name for _, _, name in kept]


def _without_generic(names: list[Row]) -> list[Row]:
    """Drop a generic name when a more precise one of its company is there."""
    precise = {n["company"] for n in names if not n["generic"]}
    family = {n["company"] for n in names if n["generic"] == "family"}
    return [
        n
        for n in names
        if not (n["generic"] and n["company"] in precise)
        and not (n["generic"] == "company" and n["company"] in family)
    ]


# --- output


def emit(payload: Mapping[str, Any]) -> None:
    json.dump(payload, sys.stdout, ensure_ascii=False, indent=2, default=str)
    sys.stdout.write("\n")


def whole_number(text: str) -> int:
    """An argparse type: a whole number, 0 or more."""
    if not text.isdigit():
        raise ValueError(text)
    return int(text)


def day_arg(text: str | None) -> date | None:
    if not text:
        return None
    try:
        return date.fromisoformat(text)
    except ValueError:
        raise ObsError(f"not a day as YYYY-MM-DD: {text}") from None


def run_main(main: Callable[[], int]) -> None:
    """Run a command: JSON on stdout; an error also as JSON, its text on stderr, exit code 1.
    Set OBSERVAITORY_DEBUG=1 to see the traceback of an unexpected error."""
    for stream in (sys.stdout, sys.stderr):
        # Titles hold letters such as "ő", which Windows code pages cannot write.
        if isinstance(stream, io.TextIOWrapper):
            stream.reconfigure(encoding="utf-8", errors="replace")
    try:
        code = main()
    except ObsError as error:
        message = str(error)
    except KeyboardInterrupt:
        sys.exit(130)
    except Exception as error:
        if os.environ.get("OBSERVAITORY_DEBUG"):
            raise
        message = f"unexpected {type(error).__name__}: {error} (OBSERVAITORY_DEBUG=1 for details)"
    else:
        sys.exit(code)
    log(f"error: {message}")
    emit({"status": "error", "error": message})
    sys.exit(1)
