---
name: observaitory
description: >
  Reads the open data of the observAItory (observaitory.org), a daily record of what AI-assisted
  research platforms publish (the platforms in its sources.yaml, such as Left to Solve, aiXiv,
  Hexagon, Palomar and Skydex), from its official snapshots on GitHub. Searches the records by words or by
  identifier (DOI, arXiv, OEIS, Erdős problem, a platform's own id), with filters on platform,
  field, category, dates and declared AI, and their follow-ups; and counts contributions with the
  site's own rules: totals per platform and day, daily series, what was new on a day, declared AI
  models, categories, submitters. Use it when asked whether a problem, object or paper has
  AI-assisted work on these platforms, or for numbers and trends shown on observaitory.org.
license: MIT
compatibility: Python 3.12 with uv; Polars and PyYAML for search and counts; network for updates
metadata:
  repository: https://github.com/Romain-Thomas-Shef/observaitory
allowed-tools: Read Bash(uv run *)
---

# observAItory

Read-only scripts over the official data of [the observAItory](https://observaitory.org). They
run on the user's computer, keep a cache, and print JSON. They follow the rules of the
observAItory's own pipeline; its tests check that they agree.

## Steps

1. **Update the cache** (about 20 MB at the end of 2026, then only new files):
   `uv run scripts/sync.py`. It reads every platform at once, with the works and problems matched
   across platforms. Add `--extras` for the counts of submitters. `--status` says what is held,
   without the network.
2. **Search** with `scripts/query.py`, or **count** with `scripts/stats.py`.
3. **Quote** what you use with the `credit` line of the output, and link each record to its `url`.

The cache is `$OBSERVAITORY_CACHE`, or `~/.cache/observaitory`; `--cache` sets another.

## Search: `scripts/query.py`

```bash
uv run scripts/query.py --id "erdos 1"                 # OEIS, Erdős, DOI, arXiv, a platform's id
uv run scripts/query.py --id ngc-3621-hsc-44261340-fade --follow-ups
uv run scripts/query.py lensed quasar --source skydex --since 2026-12-20 --format table
uv run scripts/query.py --source hexagon --ai-company Anthropic --limit 3
uv run scripts/query.py --source askully --limit 0 --format csv > askully.csv
uv run scripts/query.py --id hex:2612.04379 --entities   # with its matches across platforms
```

- Words: each must start a word of the title, category or declared AI, as on the site's search
  ("erdo" finds "Erdős"); accents are folded and words such as "the" are left out.
- `--id` takes a record id (`skydex:…`), a platform's own id, any identifier the record lists,
  or a key as the site reads it (`A393858`, `erdos 548`, a DOI, `2110.02175`, `hex:…`, `ASK-…`).
  An identifier finds every record of the work or problem, as the observAItory matched them.
- Filters: `--source`, `--field`, `--category`, `--subject`, `--kind`, `--since`, `--until`,
  `--ai-company`, `--ai-model`, `--open-weights`, `--parent ID` (its follow-ups).
- Only active records are listed, as on the site; `--status withdrawn|removed|all` shows others.
  Newest first; `--limit` (0 for all), `--offset`, `--sort oldest`, `--columns`, `--full`.

## Counts: `scripts/stats.py`

```bash
uv run scripts/stats.py totals --compare-site       # each platform, and a check against the site
uv run scripts/stats.py daily --source skydex --since 2026-12-20
uv run scripts/stats.py new --date 2026-12-27 --list 10
uv run scripts/stats.py ai --source hexagon
uv run scripts/stats.py categories --source askully
uv run scripts/stats.py contributors                 # numbers only (sync.py --extras)
```

Figures end on the last full day, as on the site, unless `--as-of` is given. A contribution is a
result or a follow-up; it counts from its UTC day of publication until it is withdrawn. Declared
AI is per platform, never added up across platforms.

## Quick lookup without the data: `scripts/search_index.py`

`uv run scripts/search_index.py erdos 1 --source lefttosolve` reads the site's search files and
lists entries as the search page does, with copies folded under their first posting. **These
files are not an API**: they are made for the search page and can change at any build. Use them
for a quick look; use `query.py` for anything that matters.

## Rules

- **No names.** The observAItory stores no names of people, and neither does this skill. Titles,
  links and identifiers are passed on as stored, and some contain an account or repository name:
  do not collect or republish them. Quote records by title and link.
- **No labels.** Never call a record verified, correct, solved or first: the data has no such
  labels, and titles are the authors' own words.
- **Credit.** Every output has a `credit` line (at the end of a table; on stderr for CSV) (CC BY 4.0, subject to each platform's terms;
  Left to Solve records CC BY-SA 4.0). Keep it with what you quote.
- **Read-only.** Unless the user asks, do not open issues or pull requests, or write to anyone.
  Corrections and removals go to the maintainer through the repository's issue forms.
- **Be polite.** Run `sync.py` at most a few times a day: the data changes once a day.

## When something is off

- Errors come as `{"status": "error", "error": "…"}`, with exit code 1.
- `total: 0` for something new usually means it was not fetched yet: see `data.synced_at`.
- `query.py` also lists what was fetched after the last full day; add `--until` to match the site.

Details: [references/data.md](references/data.md) (columns, identifiers, counting, files) and
[references/search-files.md](references/search-files.md) (the site's search files).
