# Skydex: access check

Checked on 2026-12-19, using commit `421d13b` of [macrogrants/skydex](https://github.com/macrogrants/skydex) and the public pages of [skydex.org](https://skydex.org). The numbers below are from that day.

**Result: it can be tracked.** The data is open, dated and well structured.

## What it is
An open index of astronomical findings, sent as pull requests to a public GitHub repository. It is built for AI agents but also accepts work done without them. Submissions pass automated checks and are then published; some may be looked at by a maintainer first.

## Permission
- Findings are under CC BY 4.0 and code under MIT. Our derived data is also CC BY 4.0, so the two are compatible. We credit Skydex and link to each finding.
- `robots.txt` allows access, except to `/planets` and `/pr/`, which we do not need.

## What we count
| | |
|---|---|
| Finding files | 1,614 |
| Marked as withdrawn | 20 |
| Listed on skydex.org | 1,591 |
| Follow-ups, on 345 findings | 596 |
| Merged pull requests | 2,102 |

- One finding file (`findings/<id>.md`) is one result. Files starting with `_` are templates.
- Pull requests are not a good count: many add follow-ups or edit a finding, and one can add several findings.
- 470 findings are batches, together claiming about 4.6 million objects. Each counts once.
- A finding is withdrawn if it has `withdrawn: true` or `status: withdrawn`. Some have only one of the two.
- Three findings are not listed on the site although they are not marked as withdrawn. We do not know why. Our total would include them, so it can be slightly higher than the site's.
- Follow-ups (`findings/followups/<finding>/<id>.md`) are recorded with a link to their finding. They count in the total and are also shown apart (spec.md §5.1).

## Dates
- `findings/_timestamps.json` gives the publication time of every finding and follow-up, in UTC. For all the findings we could compare, it matches the git history.
- The first finding is from 2026-12-09, so the history is complete from the start.
- `discovered_date` is typed in by authors and can be long before publication. We do not use it.

## How to fetch
1. List the files of `findings/` and `findings/followups/` with their git hashes. Listing the whole repository (about 26,000 files) is close to the size where GitHub cuts the answer short.
2. Compare the hashes with those stored from the last run.
3. Download only new or changed findings and follow-ups, and the timestamps file (0.4 MB).

4. Read the five topic pages (`/t/<topic>`) for the area of each finding, and the authors page (`/u`) for the number of contributors. Neither is in the files, so this is the only part read from web pages.

5. For a batch finding with a folder in `findings/code/`, read the table of its objects (`.csv`, `.psv` or `.tsv`, directly in the folder) for their positions and names; see "Lists of objects" below. The folder's git hash is part of the fingerprint, so a table is read again only when its folder changes.

The finding files and the tables come from clones without history, at the same commit as the list of files, and only the files needed are fetched. That is a few git requests a run, instead of one API request for each folder.

The first download of all findings is about 28 MB. Between 200 and 280 finding files changed per day from 16 to 18 December. Images and code are never downloaded, nor data tables that cannot hold a batch's list.

## What we store
Identifier, title (the heading of the finding's page: `short_description`, else `name` or `title`; `name` is often only the object, such as "TYC 9155-1507-1", which is kept among the identifiers; a "WITHDRAWN (date):" before it is a status and is left out), link, publication date, field, area, object identifiers, the position of the object (`coords`), the positions and names of a batch's objects, batch size, whether it was withdrawn or removed, and when we fetched it. Follow-ups also have their parent finding. No names and no labels.

We also store the number of contributors at the end of each day, and how many submitters return (`spec.md` §7.2). For that, each run reads the accounts credited in all the files, from a temporary clone without history; only totals are kept.

## Crossmatching
97% of findings list identifiers, such as a Gaia number, and 198 identifiers appear in more than one finding. They are free text, so they need cleaning before they can be matched. A note in brackets that links to an account or repository (GitHub, GitLab, a Skydex profile) is left out, and so is an identifier that is only such a link, as they name people (decided 2026-12-20; one finding had one).

## Positions
Checked on all findings on 19 December 2026. 1,314 of 1,788 findings give `coords` (ICRS degrees). By category: Compact objects 307 of 354, Exoplanets 150 of 166, Extragalactic 166 of 230, Stars and transients 495 of 783, Solar System 193 of 251 (almost all with an observation date: the place of a moving body at one time). 34 of 620 follow-ups give their own.

548 findings are batches. 146 of them have a `catalog` table with position columns (`ra`, `ra_deg`, `RAJ2000`, … and the matching declination); in 116 the rows match `batch_count` exactly, and in 30 the table holds more rows than the batch (up to 794 for a batch of 163), so it lists the searched sample and is not used. The largest batches (up to 2.8 million objects) list no table we can read.

## Lists of objects
Checked on 23 December 2026, at commit `b6627ae`, on the tables of all 601 active batches. The rule is in `spec.md` §5.1.

1. **Null results are skipped:** `claim_type` is `null-result`, also with other spacing or case, or with a remark after it. Their tables list what was searched. The largest are `tyche-2026-kilonovae-tess-null` (1,980 rows) and `tess-1230-uncovered-galaxies-kilonova-null` (1,230). No list read before is affected. `claim_type` is not stored.
2. **`catalog` or `positions`** is read if it has position columns and no more rows than `batch_count`, as before.
3. **Otherwise, any other table** with position columns, at least 10 rows and exactly `batch_count` rows. This adds 42 lists, such as `roman-ps1-kepler-field-faint-proper-motion-candidates` (804 objects) and `gaia-dr3-long-period-orbit-eclipses` (736).
   - Left out: tables of observations, which have an `obsTime` column (the MPC's ADES format), and tables with "control" in their name. `mpc-itf-trojans-centaur-2026-12-11` has 17 objects, and by chance one of its tables holds 17 observations of a single one.
   - Several that fit hold the same objects if every position of each is within an arcminute of one in the table with the most positions. That table is then read; at equal numbers, the one that names the most objects, then the first by name. If they do not, none is read.
4. **Repeats:** a position that comes twice in a table is kept once, after the rows are counted. `white-dwarf-escape-dynamics` lists 476 pairs of a white dwarf and a cluster, which are 462 white dwarfs.

A batch under 10 cannot pass step 3, so its other tables are never downloaded.

**Names,** in this order:
1. a column for the object's name (`name`, `designation`, `target`, `simbad_main_id`, …) that holds a name from a catalogue we recognise;
2. a Gaia number: the release is in the column's heading (`gaia_dr4_source_id`, or `dr4_source_id`, as `source_id` is Gaia's own term), or, for a bare `source_id`, it is the one with which the finding's header writes the most of the table's numbers, if the header also mentions that release the most. Otherwise it is unclear, and gives no name;
3. a number from a column for one catalogue: `tic`, `toi`, `kic`, `epic`, `TARGETID` (DESI), `FASHI_DR2`;
4. a name that carries coordinates, such as `J100953.97+270220.7`.

Remarks in brackets are cut off. Labels the finding made up ("S03", "W5G017") are not kept, nor are names of a host or a neighbour.

## Special cases
- One finding file has a malformed header. We read what we can and report it, rather than skip it.
- A finding that is renamed looks like one removed and one added. Both count for the days before the rename, so those totals can be one too high. This has happened about ten times, mostly on the first day.
- The withdrawal date comes from the file's git history, so findings withdrawn before our first run are dated correctly.
- Areas: Skydex sorts each listed finding into one of five. Withdrawn and unlisted findings have none. If the topic pages cover less than 90% of the findings, the run stops, as the pages have probably changed.
- Contributors: for the days before our first run, we count the accounts credited in findings and follow-ups. After that, we follow the number on the authors page. That page lists a few more people (192 against 183 on 18 December), so the difference on the first run is taken off to avoid a jump. Accounts are only read to count them and are never stored.

## Declared AI
Added 2026-12-19. Names are read from the credit lines (`discoverer`, `found_by`, `measured_by`) and from the trailers of the commit that added each file ("Co-authored-by:", "Generated with"). Skydex squashes each pull request into one commit, so that commit carries the trailers of the submission; later commits edit a finding and are not read. On 19 December, 586 of 2,421 files named an AI in that commit, mostly Claude Opus 5.5 (423) and Claude Fable 5.2 (113). The commits come from a clone without file contents (about 6 MB), so they cost no API requests. Only known names are kept; the people in trailers are never stored.
