# Hexagon: access check

Checked on 2026-12-19, using Hexagon's public read API ([`/api/v1`](https://hexagonmath.org/api/v1), version 1.13.0-beta), its [about page](https://hexagonmath.org/about) and its licence pages. The numbers below are from a full listing taken that day, up to 02:08 UTC.

**Result: it can be tracked.** The API is open, documented and dated from the start. Whether others may reuse the metadata is not stated (see Permission).

## What it is
A repository for research works in the mathematical sciences and theoretical computer science, run by the Hexagon Mathematics Foundation and created in response to AI's effect on mathematics research. Contributors sign in with ORCID and upload TeX sources; works are screened automatically, checked by a moderator for now, and then published. Acceptance is not a judgement of correctness. AI systems cannot be listed as contributors. Everything on Hexagon is included, whether or not a work declares AI use.

## Permission
- `robots.txt` allows the read API (`/api/v1/works`). It forbids `/search`, `/api/query` (the arXiv-style interface) and the submission and account routes, which we do not use.
- No rate limit is documented. We send one request per second.
- Each work carries the licence its authors chose: CC BY 4.0 (4,900), CC0 (434), CC BY-SA 4.0 (409), HEX 1.0 (220), HEX NOAI 1.0 (51), CC BY-NC-ND 4.0 (19). HEX 1.0 lets Hexagon distribute a work and grants others nothing; HEX NOAI 1.0 adds that no one may use the work to train AI models.
- We store metadata and links only, never papers or abstracts. The terms do not say whether others may reuse the metadata. We think a title, dates and subject codes may be indexed, as citation indexes do, but this is not confirmed (Q8). It can be asked of admin@hexagonmath.org before the site goes public.

## What we count
| | |
|---|---|
| Works | 6,033 |
| Withdrawn, still listed | 43 |
| Works with more than one version | 1,077 (up to version 8) |
| Accounts that submitted works | 1,325 |

- One work (one identifier, e.g. `2612.04148`) is one result. Later versions are revisions of it and do not count again.
- Withdrawn works stay in the list with status `withdrawn`. They are recorded but not in the total.
- Subjects: mathematics 5,202, computer science 539, mathematical physics 167, quantum physics 114, statistics 11. The source is shown as Mathematics. Its areas are the three groups Hexagon's front page sorts subjects into: Mathematics (`math.*`), Theoretical computer science (`cs.*`) and Related fields (`math-ph`, `quant-ph`, `stat.TH`). Each work's own subject code (e.g. `math.NT`) is kept with its identifiers.

## Dates
- `publishedAt` is when a work first became public, in UTC. A later version does not change it.
- The first work is from 2026-09-01; six more came on 26 and 27 September, before the public opening on 28 September. They are public, so they count.
- The history is complete from the start: 38 works in September, 529 in October, 1,452 in November, 4,014 up to 19 December. The busiest day so far is 16 December, with 520.
- The list does not give the withdrawal date. Each withdrawn work's own record (`/api/v1/works/<id>`) has `withdrawnAt`.

## How to fetch
1. List every work, newest first, 100 per request with the cursor the API returns: 61 requests, about 18 MB, about a minute at one request per second. The list is sorted by `publishedAt`, so revisions and withdrawals do not move a work up; listing everything each day is how we see them. The number listed must match the total Hexagon gives on the first page. Works posted while we read are not in our list, as it goes from the newest to the oldest from the moment we start, so they are left for the next day (changed 2026-12-30: comparing with the last page failed once Hexagon received about 1,000 works a day). If the numbers do not match, as when a work is withdrawn or hidden while we read, the list is read again, up to three times, and the run then stops rather than take missing works for removed ones.
2. Compare each work with what we stored, using a fingerprint of the fields we keep.
3. For each newly withdrawn work, read its own record once for the withdrawal date (43 the first time).

Papers, sources and PDFs are never downloaded.

## What we store
Identifier, title, link, first publication date, area, whether and when it was withdrawn, and when we fetched it. The subject code, MSC codes, the tags the authors gave, and the arXiv id and DOI if any, are kept as identifiers, each named by its kind (e.g. `tag: OEIS A114137`).

The version number and licence are read to notice a change, but not stored.

The AI tools a work declares (`tools`) are stored too, as known names only (spec.md §7.1).

We also store the number of submitting accounts at the end of each day, worked out again from each day's listing. Account ids are only read to count them and are never stored.

Not stored: abstracts; authors' names, ORCID iDs and account ids; the labels `humanUnderstanding` and `authorshipMode`.

## Crossmatching
- 130 works mention Erdős in their title or tags, and 23 cite an OEIS A-number (`A\d{6}`).
- 54 works give an arXiv id. None has a DOI yet; Hexagon plans to add them.

## Special cases
- Author entries are not linked to people: every entry has its own id, even for the same person, so contributors are counted by submitting account instead.
- 154 works with several versions were first published after their latest version was made, by up to six days. These are revisions made during moderation, before the work went public.
