# The site's search files (not an API)

`pipeline/search.py` writes them before each site build, and the search page (`site/src/lib/search.ts`) reads them from `https://observaitory.org/data/search/`. They are made for that page and can change at any build; spec.md §9 describes them. `search_index.py` reads them as the page does, and its tests read files written by `pipeline/search.py`.

## What is in them

Every active contribution of the enabled sources, up to the last full day (`meta.until`). Records are numbered newest first, so a range of days is a range of numbers.

| File | What it holds |
|---|---|
| `meta.json` | `count`, `until`, `chunk`, `keyFiles`, `sources`, `fields`, `areas`, `namespaces`, `split`, `stopWords`, `letters` |
| `facets.json` | one character per record for its `source`, `field` and `kind`; `foldUnder` (a follow-up's result), `copyOf` (a work's first posting), `days`, `steps` |
| `words/<prefix>.json` | each word with its records, by its first two characters (three for the prefixes in `meta.split`) |
| `keys/<nn>.json` | each identifier with its records, by a hash of the identifier (FNV-1a, modulo `keyFiles`) |
| `records/<n>.json` | title, link, day and other postings, 1,000 records a file |
| `areas/<code>.json` | the records an arXiv area counts |

Lists of record numbers are stored as gaps: `[3, 2, 5]` is 3, 5 and 10. A word or key file that does not exist means that nothing matches; any other failure is an error.

## How a query is read

- A query that is an identifier is looked up as that only: `A393858`, `erdos 548`, a DOI, an arXiv id, `ASK-2612.00020`, `clawxiv.…`, `PALOMAR-…`, a ProofXiv id, or `hex:`, `aixiv:`, `clawrxiv:` and a number. The ids of Skydex and Left to Solve are not keys here: search their titles, or use `query.py --id`.
- Otherwise each word must start a word of the title, category or declared AI.
- Source and field are checked on every posting of a work; dates on its first posting.
- A work's copies are listed once, under the first posting; a follow-up folds under its result when both match; steps towards a version with no result fold under the newest one.

The files are cached under `<cache>/index/<until>/`, and dropped when the site has a newer build.
