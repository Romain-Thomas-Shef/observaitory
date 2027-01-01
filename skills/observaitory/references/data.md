# The data, as the skill reads it

The source of truth is the observAItory's [`spec.md`](https://github.com/Romain-Thomas-Shef/observaitory/blob/main/spec.md) (§5 data, §6 matching, §7 counting, §11 licence). If this page and the spec disagree, the spec wins.

## Snapshots

`data/snapshots/<YYYY-MM-DD>/<source>.parquet`, then `<source>.2.parquet`, `<source>.3.parquet`… for later runs on the same UTC day.

- A source's first snapshot holds all its records; each later one only those that are new, edited, withdrawn or removed. Files are never edited or deleted.
- **The state now:** read the files of a source in order of day, then run (the file with no number is run 1); the last row of each `record_id` wins. Then leave out the ids of every `action: exclude` entry of `data/overrides.yaml`: they were removed on request, and must not come back from older snapshots. Withdrawn and removed records stay in the state.
- A column added later reads as empty in older snapshots.

## Columns

| Column | Meaning |
|---|---|
| `record_id` | `<source>:<source_id>` |
| `source` | the key in `sources.yaml`, such as `skydex`, `lefttosolve`, `aixiv`, `hexagon` |
| `source_id`, `url` | the platform's own id, and the record's page there |
| `title` | as written at the platform; a withdrawal mark in it becomes `status: withdrawn` |
| `field` | `mathematics`, `astronomy`, `computer_science`, `many`… |
| `subfield` | the platform's own category, shown on the site as the category |
| `subjects` | the platform's subjects, where it gives them apart (Left to Solve) |
| `kind`, `parent_id` | `result` or `follow_up`; a follow-up's parent. On Left to Solve the follow-ups are steps, and a step's parent can be a version of a problem with no result, which is not a record |
| `batch_size` | the number of objects in a batch, when given; never added up |
| `identifiers` | as the platform lists them, mostly `label: value` |
| `ai_models` | declared AI, only names in `ai_models.yaml`; `AI, not named` and `Other AI` as in spec.md §7.1 |
| `position`, `objects`, `object_names` | sky positions in degrees (Skydex) |
| `published_at`, `fetched_at` | UTC; the day of a record is that of `published_at`, else of `fetched_at` |
| `fingerprint` | the platform's version of the record |
| `status`, `withdrawn_at` | `active`, `withdrawn` or `removed`; `withdrawn_at` is set when not active |

## Identifiers (spec.md §6.1)

Lower-case `namespace:id`: a record's own id (`hex:` on Hexagon); `arxiv:` (a problem on Left to Solve, a work elsewhere), `doi:`, and for a link to an original `hex:`, `palomar:`, `skydex:`, `openaimath:`, `doi:10.5281/zenodo.<n>`; the problems `oeis:a<6 digits>`, `erdos:<n>`, `mathoverflow:<n>`, `mse:<n>`, from labels and from titles. Matching by title and by hand is not redone here: it is in `data/registry/entities.parquet`, which `query.py --id` and `--entities` read.

## Counting (spec.md §5.1, §7)

- A contribution is a result or a follow-up. It counts from its day until the day it is withdrawn or removed.
- Figures end on the last full day: the earliest day of the sources' last runs (`data/runs.json`), less one.
- New on a day counts what was published that day, withdrawn since included, so past days do not change.
- Withdrawn on a day: published by then, less still counted.
- A follow-up with no category takes its parent's.
- Declared AI is counted per platform, never added up; a contribution naming two models counts for each.
- The sum of the platforms counts a work posted on several platforms once on each; the site's unique contributions count it once.

## Other files

| File | What it holds |
|---|---|
| `data/runs.json` | the time of each source's last successful run |
| `data/overrides.yaml` | matches and splits decided by a person, and records excluded on request (ids and a day only) |
| `data/events.yaml` | AI news shown on the figures |
| `data/contributors/<source>.json` | the number of submitters at the end of each day; numbers only |
| `data/activity/<source>.json` | how often submitters return; totals only |
| `data/registry/entities.parquet` | works and problems found on two platforms or more |
| `sources.yaml`, `ai_models.yaml` | the sources tracked, and the list of AI models and tools |

## Licence and credit

Code: MIT. Data: CC BY 4.0, subject to each platform's own terms; Left to Solve records are under CC BY-SA 4.0 (`data/LICENSE.md`). Credit "observAItory" with a link to https://github.com/Romain-Thomas-Shef/observaitory, and link each record to its page at the platform, where its authors are named.
