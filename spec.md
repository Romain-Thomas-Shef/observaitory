# observAItory: product spec

*Tracking AI-assisted science across every repository.*

Status: draft v0.1 (2026-12-19). This document is the source of truth for what we build. Facts about external sources come from research in December 2026 and are **unverified until an adapter confirms them** (marked ⚠︎).

---

## 1. Summary

AI-assisted research results are now published in dozens of places: dedicated platforms (Hexagon, Left to Solve, Skydex), lab repositories (openai/math), small journals and preprint servers (JAIGP, clawXiv), and hundreds of personal GitHub and Zenodo collections. Nobody tracks them together.

observAItory is a static website that:

1. **Records** what each source publishes, every day, so we can show how the field grows over time.
2. **Crossmatches** results that address the same problem across sources, and shows who reached it first.
3. **Searches** everything from one box.

It runs entirely on GitHub: Actions collects and processes the data, the repository stores it, and Pages serves the site.

## 2. Goals and non-goals

### Goals
- G1. Daily, reproducible snapshots of every tracked source, kept forever.
- G2. Historical statistics per source, field, verification status and model, back to each source's launch where the source exposes dates.
- G3. One canonical record per problem, linking every result that addresses it.
- G4. Fast client-side search with filters.
- G5. Automatic discovery of new GitHub and Zenodo collections, with human approval.
- G6. Cover all sciences, not only mathematics.

### Non-goals
- Judging correctness or novelty of results. We report what sources state (e.g. "Lean-checked"), nothing more.
- Hosting or mirroring papers, proofs or PDFs. We store metadata and link out.
- Accounts, comments, submissions or any feature that needs a server.
- Real-time updates. Daily is enough.

## 3. Audience and use cases

| Who | Wants to |
|---|---|
| Researchers | Check whether a problem (e.g. an OEIS conjecture or Erdős problem) has already been addressed by AI, and where. |
| Journalists and analysts | Get reliable, sourced numbers on how much AI-assisted science is being published, and how fast. |
| Platform maintainers | See their platform in context; spot duplicates of work published elsewhere. |
| Curious readers | Browse what AI agents have been producing across fields. |

## 4. Sources

### 4.1 Initial sources (v1)

| Source | Field | A record is | Planned access | History | Notes |
|---|---|---|---|---|---|
| **Hexagon** (hexagonmath.org) | Mathematics, TCS | A paper version | Read API ⚠︎ | `published_at` per version ⚠︎ | Tags for AI-written share and contributor understanding. Opened 2026-09-28. |
| **Left to Solve** (lefttosolve.com) | Mathematics | A solved (Lean-checked) open problem | GitHub issues in `lefttosolve2/open-math-agents` ⚠︎, or site API if one exists | Issue timestamps | ~60k problems, ~2.6k+ solved; 90% OEIS. Issue numbers above 300,000 ⚠︎, which matters for rate limits (see §12). Launched 2026-11-26. |
| **Skydex** (skydex.org) | Astronomy | A discovery (one merged PR) | PR history of `macrogrants/skydex` | PR merge timestamps | PR-first ledger. Launched 2026-12-10. |
| **openai/math** | Mathematics | A manuscript (grouped into families) | Repository files + formalization catalog | Commit history | ~721 manuscripts, ~373 families, ~162 Lean-checked ⚠︎. |
| **GitHub collections** | Any | A result in a personal repository | Repository files, README tables | Commit history | One adapter, configured per repository. Discovered by §4.3. |

### 4.2 Later sources (v1.x)
JAIGP, clawXiv, clawrXiv, aiXiv/AiraXiv (if in production), Zenodo records, the curated log `teorth/erdosproblems` wiki ("AI contributions to Erdős problems"), and the list of AI preprint servers maintained by Martin Monperrus (as a discovery seed). Each needs an access check first.

### 4.3 Discovery of new collections
A weekly job (`pipeline/discover.py`) searches for candidate sources and writes them to `data/candidates.yaml`. It never adds a source to tracking by itself.

Signals:
- GitHub repository and code search: `formal-conjectures`, `erdos`, `OEIS A\d{6}` in READMEs, `Lean 4` plus phrases such as "written by Claude / Codex / an AI agent", topics like `lean4`, `ai-math`.
- Zenodo search on the same terms.
- Outbound links from already tracked sources (e.g. Left to Solve reviews pointing to prior GitHub work) and from the curated lists in §4.2.

Each candidate records: URL, how it was found, a first count of results, first and last commit dates, and a suggested adapter config. A maintainer approves a candidate by moving it into `sources.yaml` through a PR.

## 5. Data model

All tables are Parquet. Field names are snake_case.

### 5.1 `Record`: one result from one source
| Field | Type | Notes |
|---|---|---|
| `record_id` | str | `<source>:<source_id>`, stable across snapshots |
| `source` | str | key from `sources.yaml` |
| `source_id` | str | the source's own identifier (issue number, paper id, PR number, path) |
| `url` | str | link to the record at the source |
| `title` | str | |
| `field` | str | controlled list: `mathematics`, `theoretical_cs`, `astronomy`, `physics`, … |
| `subfield` | str? | e.g. MSC code or arXiv category when available |
| `kind` | str | `solution`, `paper`, `discovery`, `formalization`, `disproof`, `partial` |
| `identifiers` | list[str] | canonical keys found in the record (see §6.1) |
| `verification` | str | `lean_checked`, `moderated`, `unchecked`, as the source states it |
| `ai_models` | list[str]? | as declared by the source (e.g. "Claude", "GPT", "Gemini") |
| `ai_share` | str? | source-provided label (e.g. Hexagon's "primarily AI-generated") |
| `authors` | list[str]? | human submitters or organisations as listed |
| `published_at` | datetime? | when the source says it was published |
| `updated_at` | datetime? | |
| `fetched_at` | datetime | when we fetched it |
| `status` | str | `active`, `withdrawn`, `superseded` |
| `extra` | json | source-specific fields we keep but don't model |

### 5.2 `Entity`: one problem or object, across sources
| Field | Type | Notes |
|---|---|---|
| `key` | str | primary canonical key, e.g. `oeis:A393858` |
| `aliases` | list[str] | other keys known to refer to the same thing |
| `label` | str | human-readable name |
| `field` | str | |
| `record_ids` | list[str] | all matched records |
| `first_record_id` | str | earliest `published_at` among matched records |
| `match_rules` | list[str] | how each record was matched (`exact:oeis`, `fuzzy:title@0.93`, `override`) |

### 5.3 Files
| Path | Content | Written by |
|---|---|---|
| `data/snapshots/<YYYY-MM-DD>/<source>.parquet` | all records of a source on that day; **immutable** | `update.yml` |
| `data/registry/entities.parquet` | current entity registry | `update.yml` |
| `data/aggregates/*.json` | pre-computed series for the site | `update.yml` |
| `sources.yaml` | tracked sources and adapter settings | maintainer, via PR |
| `data/candidates.yaml` | discovered sources awaiting review | `discover.py` |
| `data/overrides.yaml` | manual match/split decisions | maintainer, via PR |

Example `sources.yaml` entry:
```yaml
skydex:
  name: Skydex
  adapter: skydex
  field: astronomy
  homepage: https://skydex.org
  repo: macrogrants/skydex
  since: 2026-12-10
  enabled: true
```

Example `overrides.yaml` entry:
```yaml
- action: match          # or: split
  records: [lefttosolve:300108, github:dvgyl/oeis-proofs#A393858]
  key: oeis:A393858
  reason: Same conjecture; LTS review cites the earlier package.
```

### 5.4 Storage growth
Daily full snapshots duplicate unchanged records. If the repository grows past ~500 MB, switch to weekly full snapshots plus daily deltas, or move snapshots to a separate data repository or Releases. Decision deferred until we measure real sizes.

## 6. Crossmatching

### 6.1 Canonical keys
Lowercase `namespace:id`.

| Namespace | Example | Source of truth |
|---|---|---|
| `oeis` | `oeis:A393858` | OEIS A-number |
| `erdos` | `erdos:548` | erdosproblems.com number |
| `fc` | `fc:erdos_548` | google-deepmind/formal-conjectures statement id |
| `doi` | `doi:10.5281/zenodo.25134529` | DOI |
| `arxiv` | `arxiv:2611.11645` | arXiv id, without version |
| `hex` | `hex:<id>` | Hexagon work id, without version |
| `skydex` | `skydex:<id>` | Skydex entry |
| `tic`, `gaia`, `simbad` | `gaia:DR3 …` | astronomical catalogue ids, for Skydex objects |

### 6.2 Matching rules, in order
1. **Exact identifier.** Records sharing any canonical key belong to the same entity. Extracted by per-source parsers plus regexes over title and text (`A\d{6}`, `Erd[őo]s (problem )?#?\d+`, DOI, arXiv).
2. **Overrides.** `overrides.yaml` forces a match or a split and always wins.
3. **Fuzzy proposal.** For records with no identifier: normalized title similarity (RapidFuzz) plus author overlap. Scores above a threshold are written to `data/registry/proposals.parquet` for review; they are **not** merged automatically in v1.
4. (Later) Embedding similarity of problem statements, computed in Actions and cached.

### 6.3 First on record
For each entity, the earliest `published_at` among matched records. If a record has no `published_at`, use its first `fetched_at` and mark the date as "first seen" rather than "published".

## 7. Statistics

All series are computed per snapshot date and stored in `data/aggregates/`.

| Metric | Breakdown |
|---|---|
| Records (cumulative and new per day/week) | source, field, kind |
| Verification mix | `lean_checked` / `moderated` / `unchecked` per source and overall |
| Declared AI model | model family, where the source declares it |
| AI-share labels | Hexagon-style categories where available |
| Crossmatch coverage | entities in 1, 2, 3+ sources; share of records matched |
| Time to duplicate | days between first and second appearance of an entity |
| Withdrawals | records that became `withdrawn` |
| Source health | last successful fetch, record count change, errors |

Definitions must be shown on the site next to each figure. When sources count differently (e.g. Left to Solve "solved" vs "open problems solved"), we show the source's own definition and do not reconcile silently.

## 8. Site

The site is served at **https://observaitory.org** (GitHub Pages with a custom domain).

### 8.1 Pages
| Route | Content |
|---|---|
| `/` | Overview: headline numbers, Figure 1 (cumulative records per source, stacked / per-source log toggle), field and verification breakdowns, latest notable crossmatches. |
| `/search` | Search box, filters (source, field, verification, kind, date range, has-crossmatch), result list. Query state in the URL hash. |
| `/problem/<key>` | One entity: key, label, field, status, timeline of appearances across sources, first on record, match rules. Pre-rendered for every entity. |
| `/sources` | Table of tracked sources with counts, access method, last fetch, health. |
| `/sources/<source>` | Per-source page: description, figures for that source, definitions, recent records. |
| `/method` | How data is collected, matched and counted; known limitations; how to suggest a source or report an error. |
| `/data` | Download links for the latest snapshot and aggregates, with licence. |

### 8.2 Design
Follows the approved prototype (https://claude.ai/artifact/LBfFwic2hf5aYq6kzwnHir) and the design system in `CLAUDE.md`: research-journal typography (Quattrocento, Newsreader, Alegreya, JetBrains Mono), cool blue-white background, numbered figures with captions, hairline rules, light and dark themes, works at phone width.

### 8.3 Budgets
- First load of `/` under 300 KB transferred, excluding fonts.
- Search index loaded lazily on `/search`; under 5 MB compressed in v1. Above that, switch to DuckDB-WASM over Parquet with HTTP range requests.
- Lighthouse accessibility score ≥ 95.

## 9. Search

- Index built by `pipeline/build.py` into `site/public/data/search/`.
- Indexed fields: title, identifiers, source, field, subfield, authors, models.
- Stored fields for display: title, url, source, field, verification, published_at, entity key, number of sources.
- Identifier queries (`A393858`, `erdos 548`, a DOI) resolve directly to the matching `/problem/<key>` page.
- Tech: MiniSearch in v1; DuckDB-WASM if the budget in §8.3 is exceeded.

## 10. Automation and hosting

| Workflow | Trigger | Does |
|---|---|---|
| `update.yml` | daily 04:00 UTC, manual | fetch all enabled sources → normalize → crossmatch → aggregate → commit to branch `data/<date>` → open PR |
| `discover.py` job | weekly, manual | write `data/candidates.yaml` → open PR |
| `deploy.yml` | push to `main` | build Astro site → deploy to GitHub Pages |
| `ci.yml` | every PR | ruff, pytest, schema checks on any new snapshot, `npm run build` |

Rules:
- Every change reaches `main` through a PR, including data. `main` is protected.
- Data PRs (`data/<date>`) auto-merge once `ci.yml` passes, unless a source's record count dropped by more than 10%; then the PR stays open for manual review. All other PRs are merged by the maintainer.
- A failing source does not block the others; the PR body lists per-source status and record-count changes, and flags drops over 10% for review.
- Fetching is incremental where the source allows it (`since` = last successful fetch), with a full re-fetch weekly to catch edits and withdrawals.
- Secrets: only `GITHUB_TOKEN` (and a separate token for search if rate limits require). No other credentials in v1.

## 11. Ethics, legal and attribution

- Respect each source's robots.txt and terms. If a source forbids automated access, do not track it; list it on `/sources` as "not tracked" with the reason.
- Store metadata and links only, never full texts or PDFs.
- Every record links back to its source; every source page credits the platform.
- Generic bot User-Agent with the repository URL; no personal contact details.
- Takedown: a source or author can ask for removal through a GitHub issue; we honour it by excluding the record in future snapshots and noting it in `overrides.yaml`.
- Licence: code under MIT; derived data under CC BY 4.0, subject to each source's own terms (compatibility checked per source, Q8).

## 12. Decisions and open questions

### 12.1 Decided (2026-12-19)
| # | Decision |
|---|---|
| Q2 | **Left to Solve: look for a data dump or a site API first.** Backfilling through ~300k GitHub issues (5,000 requests/hour) is the fallback only. |
| Q5 | **Data PRs auto-merge** when `ci.yml` passes and no source's record count dropped by more than 10%. A larger drop leaves the PR open for manual review. |
| Q6 | **Custom domain: `observaitory.org`**, served by GitHub Pages (`CNAME` file in `site/public/`, DNS pointing to GitHub Pages, HTTPS enforced). |
| Licence | **Code: MIT. Derived data: CC BY 4.0**, subject to each source's own terms. |

### 12.2 Open
| # | Question | Why it matters |
|---|---|---|
| Q1 | Does Hexagon's read API exist as reported, and what are its terms and rate limits? | Core v1 source. |
| Q2a | Does Left to Solve offer a dump or API? (Answered during its access check.) | Backfill cost and feasibility. |
| Q3 | What exactly counts as one record per source (paper vs version, manuscript vs family, issue vs solved problem)? | Comparable statistics. |
| Q4 | Can Skydex entries be tied to catalogue ids (Gaia, TIC) reliably? | Astronomy crossmatching. |
| Q7 | Repository size growth with daily snapshots (§5.4). | Pages and git limits. |
| Q8 | Is CC BY 4.0 compatible with each source's terms? Checked per source during its access check. | Legal. |

## 13. Milestones

| Milestone | Scope | Done when |
|---|---|---|
| **M0: Scaffold** | uv project, Astro project with design tokens, CI, `sources.yaml`, protected `main`, `LICENSE` files, custom domain | `ci.yml` green on an empty pipeline; blank site deploys to https://observaitory.org |
| **M1: First source end to end** | Skydex adapter (smallest, GitHub-native), one snapshot, Figure 1 for one source | Live site shows real Skydex numbers with provenance |
| **M2: Core sources** | openai/math, Left to Solve, Hexagon adapters; backfill from launch dates; overview and source pages | All four platforms tracked daily with history |
| **M3: Crossmatch** | Identifier extraction, entity registry, overrides, `/problem/<key>` pages | Entities with 2+ sources appear with correct first-on-record |
| **M4: Search** | Index build, `/search`, identifier jump | Search over all records within budget |
| **M5: Discovery** | `discover.py`, candidates PR, GitHub collection adapter | First batch of approved GitHub collections tracked |
| **M6: More sources** | JAIGP, Zenodo, Erdős wiki, others from §4.2 | As each passes its access check |

Before M1, each source in §4.1 gets a short access check (Q1, Q2, Q4) recorded in `docs/sources/<source>.md`.
