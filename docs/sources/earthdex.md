# Earthdex: access check

Checked on 2027-01-02, using commit `f786c18` of [dexes-org/earthdex](https://github.com/dexes-org/earthdex) and the public pages of [earthdex.org](https://earthdex.org). The numbers below are from that day.

**Result: it can be tracked.** The data is open, dated and in the format of [Skydex](skydex.md), its sister project.

## What it is
An open index of findings about the Earth, sent as pull requests to a public GitHub repository. It is meant for citizen scientists and AI agents, and also accepts work done without AI. Submissions pass automated checks and are then published; nobody reviews them first. Findings about ancient scripts, texts and history belong on another sister project, Pastdex.

## Permission
- Findings are under CC BY 4.0 and code under MIT. We credit Earthdex and link to each finding.
- `robots.txt` allows access, except to `/pr/`. We do not read the website at all.

## What we count
| | |
|---|---|
| Findings | 58 |
| Follow-ups | 1 |
| Marked as withdrawn | 0 |
| Batches, each counting once | 14 |
| Accounts credited | 12 |

- One file (`findings/<id>.md`) is one result, and `findings/followups/<finding>/<id>.md` is a follow-up. Files starting with `_` are templates, and deeper Markdown files belong to a follow-up's code.
- The site's map lists the same 58 findings, and its page of contributors the same 12 accounts.

## Dates
`findings/_timestamps.json` gives the publication time of every finding and follow-up, in UTC. The first is from 2026-12-24, so the history is complete from the start. 43 of the 58 came out on 29 and 30 December. `discovered_date` is typed in by authors and is not used.

## How to fetch
1. List the files of `findings/` and `findings/followups/` with their git hashes.
2. Read them all from a temporary clone without history that holds only these files. This is needed every day to count submitters (`spec.md` §7.2).
3. Read the timestamps file.
4. If anything is new or changed, read the trailers of the commits that added the files, for the declared AI.

If the clone fails, the run stops for Earthdex that day, and the next one catches up.

## What we store
Identifier, title (`short_description`, else `name` or `title`), link, publication date, field, area, batch size, identifiers, declared AI, whether it was withdrawn or removed, and when we fetched it. Follow-ups also have their parent finding.

**Not stored:**
- **Places.** Earthdex withholds the location of archaeological sites, fossils, caves, wrecks and rare species (4 findings). We store no coordinates for any finding, and keep its identifiers only when it says `location: public`. Titles are stored as Earthdex shows them.
- **Labels,** such as `status` ("candidate", "multi-source", "expert-reviewed") and who vouched for a finding.
- **Names.** Accounts are read during the run to count them, and only totals are kept.

## Areas and fields
Each finding chooses one of six topics, which are its area: Geology (19), Biology (11), Hydrology (10), Atmosphere (8), Archaeology (7), Environment (3). Biology and archaeology are also fields of their own on our site; the others are Earth science. A topic we do not know gives no area and a warning. Follow-ups have no topic.

## Crossmatching
Identifiers are free text: scene and station names, catalogues, and DOIs. Most DOIs name a dataset or a paper that the finding used; the same dataset can serve several findings, here and elsewhere. A DOI therefore gives no matching key. A link to an Earthdex page, where another source gives it as the same work, does.

## Declared AI
Read as for Skydex: from the credit lines (`discoverer`, `found_by`, `measured_by`) and the trailers of the commit that added each file. Only known names are kept.
