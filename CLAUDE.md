# CLAUDE.md

Guidance for Claude Code when working in this repository.

## Project

**The observAItory** ("Observing AI-assisted research") is a static website, hosted on GitHub Pages, that:

1. records historical statistics from AI-assisted research platforms (Hexagon, Left to Solve, Skydex, JAIGP, …) and from individual GitHub/Zenodo collections;
2. crossmatches results that address the same problem across sources;
3. offers a client-side search engine over everything.

Scope is **all sciences** (mathematics, theoretical CS, astronomy, and whatever comes next).
The full product spec lives in `spec.md`; read it before starting any feature. If code and spec disagree, flag it rather than silently picking one.

Status: **early.** Nine sources are tracked, and `update.yml` fetches them daily into `data/` through auto-merged data PRs. Works and problems are matched across sources (`spec.md` §6). The site has its front page, the source pages, the search, the observations and the Method page, which show the official data, or labelled example data from `site/src/example-data/` or real records from a local run. The site is online at https://observaitory.org and open to search engines; `deploy.yml` publishes it after each change of `main` and three times a day (`spec.md` §12.1).

## Hard constraints

- **Static only.** GitHub Pages serves files; there is no server, no database, no runtime API. All computation happens at build time in GitHub Actions. Anything that needs a backend is out of scope unless the spec changes.
- **Never fabricate data.** Every number shown on the site must be traceable to a stored snapshot record with its source URL and fetch time. Placeholder or example data must be visibly labelled as such and must never be committed under `data/`.
- **Snapshots are append-only.** Files under `data/snapshots/<YYYY-MM-DD>/` are never edited or deleted after they are written; corrections go in a new snapshot or in `data/overrides.yaml`. After a source's first snapshot, each one holds only what changed (`spec.md` §5.4).
- **No labels, no names.** Never show or store verification or status labels (ours or the sources'), and never store authors' names or account names as data. Credit is given by linking to the source.
- **Discovered sources need human approval.** `discover.py` only writes candidates to `data/candidates.yaml`; a source is tracked only once it is added to `sources.yaml` by a person.
- **Size limits.** Published site < 1 GB, no single file > 100 MB. Prefer Parquet over JSON for anything large; keep chart JSON small and pre-aggregated.

## Stack

| Layer | Choice |
|---|---|
| Pipeline | Python 3.12, managed with **uv**; Polars + DuckDB for data; httpx for HTTP; RapidFuzz for fuzzy matching |
| Storage | Parquet snapshots committed to git; small JSON files for pages and charts, made at each site build and never committed |
| Site | **Astro** (static output), Observable Plot for figures, KaTeX for maths in titles (rendered at build time, and in the browser for search results), search over a split index written by the pipeline (`spec.md` §9) |
| Automation | GitHub Actions: `update.yml` (daily cron: fetch → normalize → crossmatch → open a data PR), `deploy.yml` (build site → Pages) |

Do not add a new dependency or framework without saying why and checking it fits the static-only constraint.

## Layout

```
pipeline/
  sources/            one adapter module per source (hexagon.py, lefttosolve.py, skydex.py, openai_math.py, github_collection.py, …)
  discover.py         searches GitHub/Zenodo for new collections → data/candidates.yaml
  sources/base.py     the adapter contract
  records.py          the common record format
  store.py            change-only snapshots, and the state rebuilt from them
  github.py, http.py  polite access to GitHub and the web
  check.py            checks the snapshots before a merge, in CI
  run.py              command line entry point
  crossmatch.py       assigns canonical problem keys
  activity.py         works out how many submitters return
  build.py            data of the front page and source pages; the entity registry
  weekly.py           writes the draft of the weekly note, with its numbers (spec.md §8.5)
  search.py           writes the search, page and observation files before each site build
  tests/              pytest; fixtures in tests/fixtures/<source>/
data/
  snapshots/<date>/   immutable Parquet per source: what changed that day
  contributors/       number of contributors per day and source, never names
  activity/           how many submitters return, and how much they post: totals per source, never names
  registry/           canonical entities (problem keys)
  candidates.yaml     discovered sources awaiting review
  overrides.yaml      manual crossmatch fixes (force-match / force-split)
site/                 Astro project
skills/observaitory/  agent skill: read-only scripts over data/, with their own copy of the rules (spec.md §14); tests in pipeline/tests/skills/
sources.yaml          tracked sources and adapter settings
spec.md
```

## Commands

```bash
uv sync                                   # install pipeline deps
uv run python -m pipeline.run --source skydex --local   # real data, into local-data/ (ignored by git)
uv run python -m pipeline.run --all       # every enabled source, into data/
uv run python -m pipeline.weekly          # draft of the weekly Control Room note, from the official data
uv run pytest                             # tests (no network)
uv run ruff check . && uv run ruff format .
cd site && npm install && npm run dev     # local site, official data from data/ (example data until it exists); dev and build first write the search and observation files, so they need uv
cd site && npm run dev:example            # local site, example data
cd site && npm run dev:local              # local site, real records from local-data/
cd site && npm test                       # site tests
cd site && npm run build                  # static build → site/dist
```

## Pipeline conventions

- **Adapter contract.** Each adapter in `pipeline/sources/` exposes `fetch(source, known, client, now) -> Listing` and `to_records(source, raw) -> Iterator[Record]`. `known` maps the records we already have to their fingerprints; a `Listing` holds everything now at the source, plus the raw content of what is new or changed. Adapters do no crossmatching and no aggregation.
- **Every record carries provenance:** `source`, `source_id`, `url`, `fetched_at`, plus `published_at` from the source when available (this is what lets us backfill history). `published_at` is when it appeared publicly at the source; all dates and days are UTC.
- **Canonical keys** are lowercase `namespace:id`: `oeis:A393858`, `erdos:548`, `doi:10.…`, `arxiv:2611.11645`, `fc:<formal-conjectures id>`, `hex:<id>`, `skydex:<id>`. Crossmatch by exact identifier first; fuzzy matching only proposes matches, with a recorded score and rule. Manual decisions go in `overrides.yaml`.
- **Counting** follows `spec.md` §5.1: one finding is one result, a batch counts once, null results count. Follow-ups count in the total and are also shown apart. Withdrawn results are recorded but not in the total.
- **Local test runs** with real data write to a folder that git ignores, never to `data/`.
- **Prefer structured access**, in this order: official API or dump → GitHub API (issues, PRs, commits, files) → HTML scraping. Scraping needs a comment justifying it.
- **Be a polite client:** respect robots.txt and terms of service, rate-limit, cache responses, and use the generic User-Agent `observaitory-bot (+https://github.com/Romain-Thomas-Shef/observaitory)`. Never put personal contact details in requests. Use `GITHUB_TOKEN` from the environment; never hard-code tokens.
- **Tests never hit the network.** Record real responses once into `tests/fixtures/<source>/` and test adapters against them. Every adapter and every crossmatch rule gets tests.
- Type hints everywhere; `ruff` for lint and format.

## Site design system

The visual style follows a research-journal look (reference: lightconeresearch.org/blog/astra-v0-1). Keep these tokens in one place (`site/src/styles/tokens.css`) and use them everywhere.

The values are those of the dark theme.

| Token | Value | Use |
|---|---|---|
| `--paper` | `#0A0F1E` | page background, dark navy |
| `--card` | `#111831` | figure panels |
| `--wash` | `#172042` | code blocks, subtle fills |
| `--text` | `#ebe7df` | body text |
| `--heading` | `#e4ecfb` | headings, brighter than the body text |
| `--ink` | `#a9b4c9` | links, primary |
| `--muted` | `#a8998a` | captions, metadata |
| `--teal` | `#7fb3bf` | secondary |
| `--gold` | `#d3a865` | accent |
| `--rust` | `#d58a72` | extra chart series |
| `--sage` | `#a3bd8a` | fifth chart series |
| `--lavender` | `#a99be0` | sixth chart series |
| `--rose` | `#d48fb4` | seventh chart series |
| `--sky` | `#86a9e8` | eighth chart series |
| `--lemon` | `#ece07a` | ninth chart series |
| `--violet` | `#9a6be0` | tenth chart series |
| `--rule` | `#a9b4c933` | hairline borders |

- Fonts (Google Fonts): **Quattrocento** for headings, **Newsreader** for body, **Alegreya** for UI and navigation, **JetBrains Mono** for identifiers, labels and code.
- Large titles with tight tracking (`letter-spacing: -0.035em`, line-height ~1.02); narrow reading column (~44rem) with wider figure plates (~64rem).
- Every chart is a figure with a caption as wide as the figure. On a page with several figures the captions are numbered ("**Figure N:** …"); the only figure of a page has no number (`spec.md` §8.2), nor do figures in Control Room notes (§8.5). Hairline rules, 4px radius, no heavy shadows.
- Text shown on the site says "platform", never "source"; code, data and docs keep "source" (`spec.md` §8.1).
- The site is dark first. The light theme, chosen with the switch in the header, gives each token a second value in `tokens.css` and changes nothing else, so check visual changes in both. Coloured text uses `--accent`, not `--gold`. Never use literal colours in components, except black and white in masks, where they are never seen.
- Must work at phone width with no horizontal page scroll.
- The approved visual prototype is the reference for layout: https://claude.ai/artifact/LBfFwic2hf5aYq6kzwnHir

## Making changes

- **Every change goes through a pull request.** Never commit or push directly to `main`. Create a branch first (`feat/…`, `fix/…`, `source/<name>`, `docs/…`), and keep each PR to one feature or source adapter. Start every branch from an up-to-date `main`, unless the maintainer says otherwise.
- **The maintainer merges.** Never merge a PR yourself. The one exception is the automated data PRs from `update.yml`, which auto-merge under the conditions in `spec.md` §10.
- **Preview visual and structural changes before committing.** Show a preview or a summary and wait for approval. Other changes can be committed in small steps on a draft PR and reviewed there.
- **The `CI` check must pass before a PR is merged** (`.github/workflows/ci.yml`). Run `ruff`, `pytest` and, for site changes, `npm run build` locally before pushing, and report failures honestly. If you add a check to the workflow, keep the job's name `CI`, as branch protection will require that name.
- **Every PR records the prompt that produced it**, except PRs opened by automation (daily data, weekly discovery):
  1. Add a file to `changelog/` named `YYYY-MM-DD_HH-MM.md`, using the local date and time the PR is made (e.g. `changelog/2026-12-19_09-31.md`).
  2. It contains the user's prompt(s) verbatim under `## Prompt`, then a short summary of the change under `## Summary`.
  3. Include the same prompt(s) in the PR description.
  4. This repository is public: replace secrets, personal details and unrelated pasted content with `[redacted: <reason>]`.
  5. Commit the entry on the PR branch so it merges with the change.
- When a source's data looks wrong or ambiguous, stop and ask rather than guessing a mapping.
- Do not commit secrets, `.env` files or `.claude/settings.local.json`.

## Commits

- Work in small steps and commit each one as you go. Each commit holds one idea that a person can review on its own: an adapter with its fixtures, a page, the spec, or the changelog entry.
- Each commit includes the tests for what it changes, and the tests pass at every commit.
- Say what the commit does and why. Keep the first line short, and always add a body giving the reason in a few short, plain lines.
- Push the branch and open the PR as a draft after the first commit, so the work can be followed. Mark it ready for review once `CI` passes.
- When a change alters what the site or pipeline does, update `spec.md` in its own commit before the code, so the intended behaviour can be read first.
- Do not rewrite commits that have been pushed. To fix an earlier step, add a new commit.
