# CLAUDE.md

Guidance for Claude Code when working in this repository.

## Project

**observAItory** ("Tracking AI-assisted science across every repository") is a static website, hosted on GitHub Pages, that:

1. records historical statistics from AI-assisted research platforms (Hexagon, Left to Solve, Skydex, openai/math, JAIGP, …) and from individual GitHub/Zenodo collections;
2. crossmatches results that address the same problem across sources;
3. offers a client-side search engine over everything.

Scope is **all sciences** (mathematics, theoretical CS, astronomy, and whatever comes next).
The full product spec lives in `spec.md`; read it before starting any feature. If code and spec disagree, flag it rather than silently picking one.

Status: **planning / pre-implementation.** Commands below are the intended ones; update this file when they actually exist.

## Hard constraints

- **Static only.** GitHub Pages serves files; there is no server, no database, no runtime API. All computation happens at build time in GitHub Actions. Anything that needs a backend is out of scope unless the spec changes.
- **Never fabricate data.** Every number shown on the site must be traceable to a stored snapshot record with its source URL and fetch time. Placeholder or example data must be visibly labelled as such and must never be committed under `data/`.
- **Snapshots are append-only.** Files under `data/snapshots/<YYYY-MM-DD>/` are never edited or deleted after they are written; corrections go in a new snapshot or in `data/overrides.yaml`.
- **Discovered sources need human approval.** `discover.py` only writes candidates to `data/candidates.yaml`; a source is tracked only once it is added to `sources.yaml` by a person.
- **Size limits.** Published site < 1 GB, no single file > 100 MB. Prefer Parquet over JSON for anything large; keep chart JSON small and pre-aggregated.

## Stack

| Layer | Choice |
|---|---|
| Pipeline | Python 3.12, managed with **uv**; Polars + DuckDB for data; httpx for HTTP; RapidFuzz for fuzzy matching |
| Storage | Parquet snapshots committed to git; small JSON aggregates for charts |
| Site | **Astro** (static output), Observable Plot for figures, MiniSearch for search (DuckDB-WASM if the data outgrows one index) |
| Automation | GitHub Actions: `update.yml` (daily cron: fetch → normalize → crossmatch → aggregate → open a data PR), `deploy.yml` (build site → Pages) |

Do not add a new dependency or framework without saying why and checking it fits the static-only constraint.

## Layout

```
pipeline/
  sources/            one adapter module per source (hexagon.py, lefttosolve.py, skydex.py, openai_math.py, github_collection.py, …)
  discover.py         searches GitHub/Zenodo for new collections → data/candidates.yaml
  normalize.py        maps raw records to the common schema
  crossmatch.py       assigns canonical problem keys
  build.py            aggregates + search index → site/public/data/
  tests/              pytest; fixtures in tests/fixtures/<source>/
data/
  snapshots/<date>/   immutable Parquet per source per day
  registry/           canonical entities (problem keys)
  candidates.yaml     discovered sources awaiting review
  overrides.yaml      manual crossmatch fixes (force-match / force-split)
site/                 Astro project
sources.yaml          tracked sources and adapter settings
spec.md
```

## Commands (intended)

```bash
uv sync                                   # install pipeline deps
uv run python -m pipeline.run --source hexagon   # fetch one source
uv run python -m pipeline.run --all       # full pipeline locally
uv run pytest                             # tests (no network)
uv run ruff check . && uv run ruff format .
cd site && npm install && npm run dev     # local site
cd site && npm run build                  # static build → site/dist
```

## Pipeline conventions

- **Adapter contract.** Each adapter in `pipeline/sources/` exposes `fetch(since: datetime | None) -> Iterable[RawRecord]` and `to_records(raw) -> Iterable[Record]`. Adapters do no crossmatching and no aggregation.
- **Every record carries provenance:** `source`, `source_id`, `url`, `fetched_at`, plus `published_at` from the source when available (this is what lets us backfill history).
- **Canonical keys** are lowercase `namespace:id`: `oeis:A393858`, `erdos:548`, `doi:10.…`, `arxiv:2611.11645`, `fc:<formal-conjectures id>`, `hex:<id>`, `skydex:<id>`. Crossmatch by exact identifier first; fuzzy matching only proposes matches, with a recorded score and rule. Manual decisions go in `overrides.yaml`.
- **Verification status** is one of `lean_checked`, `moderated`, `unchecked`, taken from what the source states, never inferred from the content.
- **Prefer structured access**, in this order: official API or dump → GitHub API (issues, PRs, commits, files) → HTML scraping. Scraping needs a comment justifying it.
- **Be a polite client:** respect robots.txt and terms of service, rate-limit, cache responses, and use the generic User-Agent `observaitory-bot (+https://github.com/Romain-Thomas-Shef/observaitory)`. Never put personal contact details in requests. Use `GITHUB_TOKEN` from the environment; never hard-code tokens.
- **Tests never hit the network.** Record real responses once into `tests/fixtures/<source>/` and test adapters against them. Every adapter and every crossmatch rule gets tests.
- Type hints everywhere; `ruff` for lint and format.

## Site design system

The visual style follows a research-journal look (reference: lightconeresearch.org/blog/astra-v0-1). Keep these tokens in one place (`site/src/styles/tokens.css`) and use them everywhere.

| Token | Light | Use |
|---|---|---|
| `--paper` | `#F5F6FA` | page background, cool blue-white (dark theme: navy `#0A0F1E`) |
| `--card` | `#ffffff` | figure panels (dark theme: `#111831`) |
| `--wash` | `#ECEEF5` | code blocks, subtle fills (dark theme: `#172042`) |
| `--text` | `#221f20` | body text |
| `--ink` | `#4e5a70` | headings, links, primary (dark theme: `#a9b4c9`) |
| `--muted` | `#8b7d70` | captions, metadata |
| `--teal` | `#3f7280` | secondary; Lean-checked |
| `--gold` | `#a67c3c` | accent; moderated, "first on record" |
| `--rule` | `#4e5a702e` | hairline borders |

- Fonts (Google Fonts): **Quattrocento** for headings, **Newsreader** for body, **Alegreya** for UI and navigation, **JetBrains Mono** for identifiers, labels and code.
- Large titles with tight tracking (`letter-spacing: -0.035em`, line-height ~1.02); narrow reading column (~44rem) with wider figure plates (~64rem).
- Every chart is a numbered figure with a caption ("**Figure N:** …"). Hairline rules, 4px radius, no heavy shadows.
- Provide a matching dark theme through the same tokens; never use literal colours in components.
- Must work at phone width with no horizontal page scroll.
- The approved visual prototype is the reference for layout: https://claude.ai/artifact/LBfFwic2hf5aYq6kzwnHir

## Working agreement

- **Every change goes through a pull request.** Never commit or push directly to `main`. Create a branch (`feat/…`, `fix/…`, `source/<name>`, `docs/…`), push it, and open a PR with `gh pr create`. Never merge a PR yourself; the maintainer merges.
- This applies to automation too: `update.yml` commits data to a branch and opens a PR instead of pushing to `main`.
- **Show before committing.** For anything visual or structural, present a preview or a summary of the change and wait for approval before committing.
- Keep commits small and focused; one feature or source adapter per PR.
- Run `ruff` and `pytest` (and `npm run build` for site changes) before proposing a commit; report failures honestly.
- When a source's data looks wrong or ambiguous, stop and ask rather than guessing a mapping.
- Do not commit secrets, `.env` files or `.claude/settings.local.json`.
