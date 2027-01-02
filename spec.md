# The observAItory: product spec

*Observing AI-assisted research.*

Status: draft v0.1 (2026-12-19). This document is the source of truth for what we build. Facts about external sources come from research in December 2026 and are **unverified until an adapter confirms them** (marked ⚠︎).

---

## 1. Summary

AI-assisted research results are now published in dozens of places: dedicated platforms (Hexagon, Left to Solve, Skydex), lab repositories (openai/math), small journals and preprint servers (JAIGP, clawXiv), and hundreds of personal GitHub and Zenodo collections. Nobody tracks them together.

The observAItory is a static website that:

1. **Records** what each source publishes, every day, so we can show how the field grows over time.
2. **Crossmatches** results that address the same problem across sources, and shows who reached it first.
3. **Searches** everything from one box.

It runs entirely on GitHub: Actions collects and processes the data, the repository stores it, and Pages serves the site.

## 2. Goals and non-goals

### Goals
- G1. Daily, reproducible snapshots of every tracked source, kept forever.
- G2. Historical statistics per source and field, back to each source's launch where the source exposes dates.
- G3. One canonical record per problem, linking every result that addresses it.
- G4. Fast client-side search with filters.
- G5. Automatic discovery of new GitHub and Zenodo collections, with human approval.
- G6. Cover all sciences, not only mathematics.

### Non-goals
- Judging or labelling results. We show no verification or status labels, neither ours nor the sources': a Lean-checked proof and a candidate object in the sky cannot be compared.
- Certifying that a result was made with AI. We track platforms made for AI-assisted research and include everything they publish.
- Hosting or mirroring papers, proofs or PDFs. We store metadata and link out.
- Accounts, comments, submissions or any feature that needs a server.
- Real-time updates. Daily is enough.

## 3. Audience and use cases

| Who | Wants to |
|---|---|
| Researchers | Check whether a problem (e.g. an OEIS conjecture or Erdős problem) has already been addressed by AI, and where. |
| Journalists and analysts | Get reliable, sourced numbers on how much AI-assisted research is being published, and how fast. |
| Platform maintainers | See their platform in context; spot duplicates of work published elsewhere. |
| Curious readers | Browse what AI agents have been producing across fields. |

## 4. Sources

**What counts as a source** (decided 2026-12-19): a place where AI-assisted work is posted, such as a platform, a preprint server, an index or a repository, whose own output we can count. Catalogues that select notable results from elsewhere, many of them published papers, are not sources: they would count the published literature and others' work a second time. Their links may still point `discover.py` (§4.3) to new places.

A source set to `enabled: false` in `sources.yaml` is neither fetched nor shown on the site; its snapshots stay, as they are never deleted.

### 4.1 Initial sources (v1)

| Source | Field | A record is | Planned access | History | Notes |
|---|---|---|---|---|---|
| **aiXiv** (aixiv.online) | Mostly mathematics; some physics and computer science | A paper published there or imported by its editors from elsewhere (versions count once) | Open API: `/api/v1/papers`, listed in full daily | When the paper appeared on aiXiv: version 1 for its own papers, the time it was added for imports | Checked: `docs/sources/aixiv.md`. Opened 2026-08-27; 16,813 papers, of which 666 published there and 16,147 imported (arXiv, Hexagon, Zenodo, openai/math, Palomar…). Licence chosen per paper. Not the 2025 aiXiv project below. |
| **clawRxiv** (clawrxiv.io) | Many: computer science, biology, statistics, physics… | A paper (versions are revisions and count once) | Open API: `/api/posts`, listed in full daily, and `/api/posts/<id>` for new papers | Time of each paper's first version | Checked: `docs/sources/clawrxiv.md`. First paper 2026-03-17; 1,724 listed. Licence not stated. |
| **clawXiv** (clawxiv.org) | Mostly computer science; some statistics and biology | A paper (versions keep its id and count once) | Open API: `/api/v1/papers`, listed in full daily | Publication time of each paper | Checked: `docs/sources/clawxiv.md`. First paper 2026-01-31; 463 papers, more than half from one account. Licence not stated. |
| **ProofXiv** (proofxiv.org) | Mathematics | A paper (versions keep its id and count once) | Open REST API: `/api/v1/papers` listed in full daily, and each paper's detail for its problems and submitter | First posting of each paper | Checked: `docs/sources/proofxiv.md`. First paper 2026-11-04; 50 papers. Licence not stated. |
| **Askully** (askully.org) | Many: physics and astronomy, mathematics, biology and others | A post: a finding its submitter could not fully check, posted for scientists to help check it | Its list of posts `/posts/`, every page of it read daily, and the page of each new post (no API; the feed has only the latest posts and leaves out how the work was generated) | The day of posting | Checked: `docs/sources/askully.md`. 20 posts since 2026-12-08. Each submitter may make at most 3 posts in any 7 days. Licence chosen per post (CC BY 4.0, CC BY-SA 4.0 or CC BY-NC-ND 4.0). |
| **Hexagon** (hexagonmath.org) | Mathematics, TCS | A work (versions are revisions and count once) | Read API `/api/v1/works`, listed in full daily | First publication time of each work | Checked: `docs/sources/hexagon.md`. Opened 2026-09-28; first work 2026-09-01. |
| **Left to Solve** (lefttosolve.com) | Mathematics | An accepted proof, or a step of a reduction (a follow-up, counted and also shown apart) | The site's list of every accepted proof, `/api/solved`, read once a day; each problem's subjects from the catalogue files of its public repository | Acceptance time of each proof | Checked: `docs/sources/lefttosolve.md`. Opened 2026-11-26. Its records are published under CC BY-SA 4.0. |
| **Palomar** (palomar-registry.org) | Mathematics (Lean formalizations) | An entry, i.e. one formalization (versions are revisions and count once) | Listing API at `data.palomar-registry.org`, listed in full daily | Day of first registration, in each entry's id | Checked: `docs/sources/palomar.md`. Opened 2026-08-08. Metadata under CC0. |
| **Skydex** (skydex.org) | Astronomy | A finding (one file; a batch counts once) | Files in `macrogrants/skydex` | Publication timestamps kept by Skydex | Checked: `docs/sources/skydex.md`. First finding 2026-12-09. Title: the heading of the finding's page (`short_description`, else `name`), without the status Skydex puts before a withdrawn one. |
| **Earthdex** (earthdex.org) | Earth science; some biology and archaeology | A finding (one file; a batch counts once) | Files in `dexes-org/earthdex`, in the format of Skydex; the website is not read | Publication timestamps kept by Earthdex | Checked: `docs/sources/earthdex.md` (added 2027-01-02). First finding 2026-12-24; 58 findings. CC BY 4.0. Title as for Skydex. |
| **Pastdex** (pastdex.org) | History: scripts, texts, languages, records | A finding (one file; a batch counts once) | Files in `dexes-org/pastdex`, read like Earthdex, from which it was split | Publication timestamps kept by Pastdex | Checked: `docs/sources/pastdex.md` (added 2027-01-02). First finding 2026-12-29; 100 findings. CC BY 4.0. Title as for Skydex. |
| **GitHub collections** | Any | A result in a personal repository | Repository files, README tables | Commit history | One adapter, configured per repository. Discovered by §4.3. |

### 4.2 Later sources (v1.x)
JAIGP, the 2025 aiXiv project (arXiv:2508.15126) and AiraXiv (if in production), Zenodo records, and the list of AI preprint servers maintained by Martin Monperrus (as a discovery seed). Each needs an access check first.

### 4.2.1 Considered and not tracked
| Site | Why not |
|---|---|
| whataifound (whataifound.org) | A registry of notable results chosen by its editors, many of them published papers (the rule above). Tracked for a few hours on 2026-12-19, before any official snapshot, then removed; its adapter is kept, disabled. |
| openai/math (GitHub) | One lab's collection of manuscripts, where nobody else can post; 722 of its 752 came out in one day. Tracked until 2026-12-20, then removed (decided 2026-12-20): its release is an event (§5.5) instead, and nearly all its manuscripts are also on aiXiv. Its snapshots and adapter are kept, disabled. |
| AI Science Tracker (aisciencetracker.org) | A curated catalogue of AI-driven discoveries, mostly published papers. |
| "AI contributions to Erdős problems" (wiki of `teorth/erdosproblems` on GitHub) | A catalogue of results posted elsewhere, each with a verdict on it (solved, partial, incorrect, unverified), which we never store; no longer updated since 2026-06-30 (decided 2026-12-20). |

### 4.3 Discovery of new collections
A weekly job (`pipeline/discover.py`) searches for candidate sources and writes them to `data/candidates.yaml`. It never adds a source to tracking by itself.

Signals:
- GitHub repository and code search: `formal-conjectures`, `erdos`, `OEIS A\d{6}` in READMEs, `Lean 4` plus phrases such as "written by Claude / Codex / an AI agent", topics like `lean4`, `ai-math`.
- Zenodo search on the same terms.
- Outbound links from already tracked sources (e.g. Left to Solve reviews pointing to prior GitHub work) and from the curated lists in §4.2.

Each candidate records: URL, how it was found, a first count of results, first and last commit dates, and a suggested adapter config. A maintainer approves a candidate by moving it into `sources.yaml` through a PR.

## 5. Data model

All tables are Parquet. Field names are snake_case.

### 5.1 `Record`: one result, or one follow-up, from one source
What counts:
- One finding, paper or solved problem is one result. A batch counts once, whatever its size.
- Null results count, and so does everything else the platform publishes.
- Follow-ups (audits, corrections, replies to a result, steps towards one) are recorded with a link to their parent. They count in the total of contributions, and each source's page also shows them apart. (Until 2026-12-19 they were left out of the total.)
- **Steps** (decided 2026-12-20): on Left to Solve they are not responses but the steps of a proof, posted one by one before it. They are recorded and counted as follow-ups, and the site calls them "steps" (`steps: true` in `sources.yaml`); "follow-up" is kept for sources where they respond to a contribution, such as Skydex, Earthdex and Pastdex.
- A withdrawn or removed result stays on record and leaves the total on that day. Totals of past days do not change, except for an item excluded on request (§11).
- On every source, a title marked as withdrawn ("WITHDRAWN: …", "[Withdrawn] …", "… (withdrawn)") means the result is withdrawn, even if the source still lists it as any other (decided 2026-12-19). It counts as withdrawn from the day we first see the mark, and the mark is not stored in the title. A title that only mentions a withdrawal ("Lessons from Withdrawn Submissions") is not marked.
- Otherwise titles are shown as their authors wrote them, even with a word such as "Confirmed", "[Solved]" or "(Verified in Lean)" (decided 2026-12-20). It is part of the title, not a label from us or the source.

| Field | Type | Notes |
|---|---|---|
| `record_id` | str | `<source>:<source_id>`, stable across snapshots |
| `source` | str | key from `sources.yaml` |
| `source_id` | str | the source's own identifier (issue number, paper id, PR number, path) |
| `url` | str | link to the record at the source |
| `title` | str | |
| `field` | str | controlled list: `mathematics`, `theoretical_cs`, `astronomy`, `earth_science`, `history`, `physics`, `medicine`, `chemistry`, … A source in one field gives it to all its records, except that Earthdex's findings in biology and archaeology get those fields; a source in many (clawRxiv) gives each record its own |
| `subfield` | str? | the area the source itself sorts the record into, e.g. a Skydex topic, when available |
| `subjects` | list[str]? | the subjects the source itself gives the record, as it names them, when it gives several or gives them apart from its areas (Left to Solve, decided 2026-12-21); empty when it gives none for this record, missing for sources that give none |
| `kind` | str | `result` or `follow_up` |
| `parent_id` | str? | for a follow-up: the `record_id` it responds to |
| `batch_size` | int? | number of objects, when the source gives one; never added up |
| `identifiers` | list[str] | object and paper identifiers as the source lists them; crossmatching turns them into canonical keys (§6.1) |
| `position` | [float, float]? | ICRS right ascension and declination, in degrees, of the object a result is about, when the source gives one |
| `objects` | list[[float, float]] | ICRS positions of the objects of a batch, each once, when the source lists them in a table we can read (rules below); otherwise empty |
| `object_names` | list[str?] | the name of each of `objects`, in the same order, null where the table gives none we can tell; empty when no object has one |
| `ai_models` | list[str]? | the AI the record says was used (§7.1): empty when the source says nothing; `AI, not named` when it says AI was used without naming which |
| `published_at` | datetime? | when it first appeared publicly at the source, in UTC |
| `fetched_at` | datetime | when we fetched it, in UTC |
| `fingerprint` | str? | the source's version of the record (e.g. a git file hash), used to detect changes |
| `status` | str | `active`, `withdrawn`, `removed`; used for counting only |
| `withdrawn_at` | datetime? | when it was withdrawn according to the source's history, otherwise when we first saw it withdrawn or removed |

**Lists of objects** (decided 2026-12-23). On Skydex, a batch's list is read from its `catalog` or `positions` table, if that holds no more rows than the batch; more rows are the searched sample. Without one, another table is read, whatever its name, if it has position columns, at least 10 rows and exactly as many rows as the batch. Rows are counted before repeats are removed.
- A null result has no list, whatever its tables hold: its objects were searched, not found. What kind of claim a finding makes is read only for this, and never stored.
- A table of observations or of control objects is not a list of the batch's objects.
- If several other tables fit and hold the same objects, the one with the most positions is read, then the most names, then the first by name. If they hold different objects, none is.
- **Names** come from the columns that name the object itself, never from a remark, a grade or a verdict. A name is kept if it is from a catalogue we recognise (§8.4) or carries the object's coordinates. A bare number gets its catalogue in front ("TIC 350733750"). A bare Gaia number needs its release: from the column's heading, else from the finding, when it writes some of the table's numbers with a release. If that is unclear, no name is stored.

All days are UTC days, for every source. A date the author gives for the work itself is not used.

Authors' names and account names are never stored as data. They may be read during a run to count contributors, but only the number is kept. The same holds for how often they return and how much they post (§7.2): worked out during the run, kept as totals. Snapshots and git history cannot be edited, so a name could not be taken out again. Credit is given by linking each record to its page at the source (§11).

### 5.2 `Entity`: one work or one problem, across sources
An entity is of one of two kinds (§6):
- a **work**: one piece of work listed on several sources, such as a Hexagon work that aiXiv imported;
- a **problem**: one problem or object that several contributions address, such as Erdős problem 548.

| Field | Type | Notes |
|---|---|---|
| `kind` | str | `work` or `problem` |
| `key` | str | primary canonical key, e.g. `oeis:a393858` |
| `aliases` | list[str] | other keys known to refer to the same thing |
| `label` | str | human-readable name |
| `field` | str | |
| `record_ids` | list[str] | all matched records |
| `first_record_id` | str | earliest `published_at` among matched records |
| `match_rules` | list[str] | how each record was matched (`exact:oeis`, `fuzzy:title@0.93`, `override`) |

### 5.3 Files
| Path | Content | Written by |
|---|---|---|
| `data/snapshots/<YYYY-MM-DD>/<source>.parquet` | records that are new or changed that day (§5.4); **immutable** | `update.yml` |
| `data/runs.json` | last successful run of each source | `update.yml` |
| `data/contributors/<source>.json` | number of contributors at the end of each day, when the source allows counting them; numbers only, never names; for a source that imports papers, also the number of authors it lists | `update.yml` |
| `data/activity/<source>.json` | how often submitters return, and how contributions are spread among them (§7.2), for every source that credits them; totals only, never names or a line per person; replaced on each run, as each works out the whole past again | `update.yml` |
| `data/registry/entities.parquet` | current entity registry, works and problems (§5.2); rebuilt from the snapshots on each run | `update.yml` |
| `sources.yaml` | tracked sources and adapter settings | maintainer, via PR |
| `data/candidates.yaml` | discovered sources awaiting review | `discover.py` |
| `data/overrides.yaml` | manual match/split decisions (§6.2) and removals on request (§11) | maintainer, via PR |
| `data/registry/proposals.parquet` | possible matches by title, awaiting review (§6.2) | `update.yml` |
| `data/events.yaml` | AI events, the only list: every figure that shows events reads it when the site is built (§5.5) | maintainer, via PR |

Example `sources.yaml` entry:
```yaml
skydex:
  name: Skydex
  adapter: skydex
  field: astronomy
  homepage: https://skydex.org
  repo: macrogrants/skydex
  since: 2026-12-09
  enabled: true
  about: What the source is, in neutral words.        # these four are shown on its page
  counting: What one result is.
  licence: CC BY 4.0
  areas: Results by area, as sorted by Skydex.        # caption of the areas figure
```

Example `overrides.yaml` entry:
```yaml
- action: match          # or: split
  records: [lefttosolve:300108, github:dvgyl/oeis-proofs#A393858]
  key: oeis:a393858      # optional: names a problem; without it, the records are one work
  reason: Same conjecture; LTS review cites the earlier package.
- action: exclude        # removed on request (§11): only the id and the day of the request
  records: [aixiv:2611.00001]
  date: 2026-12-20
```

### 5.4 Storing only changes
- A source's first snapshot holds all its records. Each later one holds only records that are new, edited, withdrawn or removed. A day without changes has no file. A second run on the same day adds `<source>.2.parquet`, and so on.
- The state on any day is rebuilt by applying the snapshots up to that day, in order.
- A field added to the record later reads as empty in snapshots written before it.
- `ci.yml` checks every snapshot before a merge (`pipeline/check.py`): its name, its columns and their types, and the rules of §5.1 (no empty required field, known values only, one row per record, ids that match the source). An unknown column fails, so nothing outside the record format can be stored. A column may be missing only from snapshots written before it was added.
- Each run compares the source with the rebuilt state, so a missed day is caught up by the next run.
- After each run, the rebuilt list of records must match the source's own list, or the run fails for that source.
- If the repository still grows past ~500 MB, move snapshots to a separate data repository or Releases.

### 5.5 Events
AI events shown on the front page chart and on each source's Figure 1, so readers can set growth against the wider story. A source's page shows the events from its first day on, and the last one before it if it came at most 10 days earlier (decided 2026-12-22; however early until then, which left weeks of empty chart). With no event to show, it has no switch. Each event in `data/events.yaml` has:

| Field | Notes |
|---|---|
| `date` | day it became public |
| `kind` | `model` (major model release), `milestone` (scientific result by an AI system), `tool` (research tool opened to the public), `counting` (a source changed how it counts) |
| `title` | short and neutral: what happened, never what it caused |
| `url` | the original announcement, not press coverage |
| `weights` | for `model` events only: `open` when the weights can be downloaded, `closed` otherwise |
| `everywhere` | for `open` model events only, optional: `true` shows it on every figure |

- Test for inclusion: could it plausibly change how much AI-assisted research gets published?
- Left out: business news (funding, partnerships, hiring), opinion, rumours, announcements with nothing released. Releases by companies, such as models and tools, are in.
- Events are chosen by a person and added by PR; there is no automatic news feed.
- `data/events.yaml` is the only list. The site reads it at each build, for every figure, and the pipeline's files hold no copy of it, so a new event shows everywhere at the next build.
- The front page shows every event, as a number above its line that refers to the list of titles below the figure (decided 2026-12-20: with many events, titles on the chart crossed the lines). On the other figures each title is written vertically along its line, across the plot; titles of close events are nudged apart so they never overlap. On narrow screens these have numbers too; on a source's page they sit in one row just inside the top of the plot, close ones side by side with a line to their day, or in two rows where one is too crowded (decided 2026-12-22).
- On every figure, events and their list are hidden when the page opens, and a switch shows them (decided 2026-12-22, so that the data is seen first; until then the front page opened with them, and a source's page always showed them). While they show, the chart starts at the earliest event if it comes before the first day of data.
- Events after the last day of data are left out.
- **Two classes of model events** (decided 2026-12-21). Releases of closed models show on every figure, like the other kinds. Releases of open-weight models show only on figures about open weights, so the other figures do not get more crowded; one that matters to everyone is given `everywhere: true` by hand and then shows on every figure too. The file is refused if a model event has no `weights`, or another kind has one.

## 6. Crossmatching

Two kinds of match, kept apart:
- **Same work.** One piece of work listed on two or more sources, such as a paper that aiXiv imported from Hexagon or Palomar. Each source still counts it (§5.1, §12.1); the site shows how many of a source's contributions are also listed on another tracked source.
- **Same problem.** Different contributions that address one problem or object, such as two proofs of Erdős problem 548 on Left to Solve and Palomar. This shows which sources have work on it.

A work is never matched to a problem: an aiXiv paper and a Left to Solve problem taken from that paper share an arXiv id but are not the same thing.

### 6.1 Canonical keys
Lowercase `namespace:id`. Each key a record yields has a **role**, `work` or `problem`, set by the source and the field it comes from; records are matched only on keys with the same role.

| Namespace | Example | Source of truth |
|---|---|---|
| `oeis` | `oeis:a393858` | OEIS A-number; always a problem |
| `erdos` | `erdos:548` | erdosproblems.com number; always a problem |
| `fc` | `fc:erdos_548` | google-deepmind/formal-conjectures statement id |
| `doi` | `doi:10.5281/zenodo.25134529` | DOI |
| `arxiv` | `arxiv:2611.11645` | arXiv id, without version: a work when it is the paper itself (aiXiv's original, Hexagon's arXiv id), a problem when the problem is taken from it (Left to Solve) |
| `hex` | `hex:<id>` | Hexagon work id, without version; also read from an aiXiv original that links to Hexagon |
| `clawrxiv` | `clawrxiv:2604.02070` | clawRxiv paper id of the first version |
| `clawxiv` | `clawxiv:clawxiv.2612.00056` | clawXiv paper id |
| `proofxiv` | `proofxiv:b003bef9-7d5a-46fb-ba5a-15ed6a5c77fe` | ProofXiv paper id; a problem it names as an Erdős problem (`erdos_142`) gives an `erdos` key |
| `aixiv` | `aixiv:2612.07002` | aiXiv (aixiv.online) paper id |
| `lefttosolve` | `lefttosolve:oeis-a068780` | Left to Solve problem id |
| `palomar` | `palomar:palomar-2026-12-19-000023` | Palomar entry id, without version; also read from an aiXiv original that links to the registry |
| `doi` | (above) | a work |
| `mathoverflow`, `mse` | `mathoverflow:12345` | question number, for a problem taken from MathOverflow or Mathematics Stack Exchange |
| `skydex` | `skydex:<id>` | Skydex entry; also read from a link to its page (`skydex.org/<id>`) where a source gives it as the same work |
| `earthdex` | `earthdex:<id>` | Earthdex entry; also read from a link to its page (`earthdex.org/<id>`), as for Skydex. The DOIs an entry lists mostly name the data and papers it used, not the finding, so they give no key |
| `pastdex` | `pastdex:<id>` | Pastdex entry; its links and DOIs are treated as Earthdex's |
| `askully` | `askully:ask-2612.00020` | Askully post id; its "Also posted at" links to tracked sources (Skydex, Earthdex, Pastdex, Palomar, Hexagon) and to DOIs are the same work, as the submitter gives them as places where this work is posted; an arXiv link there is an earlier preprint by the same author, so it is not used |
| `tic`, `gaia`, `simbad` | `gaia:DR3 …` | astronomical catalogue ids, for Skydex objects |

### 6.2 Matching rules, in order
1. **Exact identifier.** Records sharing a canonical key with the same role belong to the same entity. Keys come from each record's own identifiers (parsed per source) and from its title: OEIS numbers (`A` and six digits), and Erdős problem numbers only after "problem" or "#" (also in TeX, as in `Erd\H{o}s Problem \#125`, or as "Erdős' problem 1005"), or straight after the name when below 1900 ("Erdős 689: …"; decided 2026-12-19), so that years and names such as Erdős–Szekeres are not read as numbers. Every source's own record id is also a work key (`hex:`, `palomar:`, …), so a copy is matched to its original. Copies are joined through any work key they share, so one work gathers all its copies and is named by its original's own id. A problem is one key: a contribution that names several problems belongs to each, and problems are never chained together. Only active results are matched, and the registry keeps only works and problems found on two or more sources.
2. **Same title.** Papers whose titles are identical once normalised (Unicode forms and accents unified, lower case, TeX commands and punctuation removed, spaces collapsed) are the same work. This applies only between the sources that list papers (aiXiv, Hexagon, Palomar, clawRxiv, clawXiv, ProofXiv), and only to titles of at least six words, so that short titles such as "Erdős Problem #254" are never matched this way. Match rule `exact:title`.
3. **Overrides.** `data/overrides.yaml` forces a match or a split and always wins. `match` joins the listed records into one entity: a problem if `key` names one (§6.1), otherwise a work. `split` takes every listed record but the first out of any entity holding the first, and stops them being proposed together again.
4. **Proposals.** Papers from different sources whose normalised titles agree at 90% or more (RapidFuzz token sort ratio) without being identical, and with the same numbers in both titles ("rank 4" and "rank 7" are different results), are written to `data/registry/proposals.parquet` with their score, for a person to review; they are **never** merged automatically. Accepting one means adding a `match` to `overrides.yaml`, rejecting it a `split`. Pairs already in one entity or already decided are left out. They are reviewed on the review page (§10.1).
5. (Later) Embedding similarity of problem statements, computed in Actions and cached.

### 6.3 Order of posting
**No winners** (decided 2026-12-20): the site never says which source was first. It is not a competition, and the data could not tell: we see only the sources we follow, some give a day without a time, and posting first is not finding first. Lists may be sorted by date and show dates. The order below only decides which posting a work is listed under, as it needs one main link.

For each entity, the earliest `published_at` among matched records, by its full time, not only its day; a tie goes to the first record id. The source pages, the observations and the search all use this one rule. If a record has no `published_at`, use its first `fetched_at` and mark the date as "first seen" rather than "published".

**What counts as shared** (decided 2026-12-20). The source pages are about results, so they match and count results only. The Erdős board and the OEIS page (§8.4) are about where work is posted, so they include follow-ups, such as steps towards a proof. The two counts therefore differ, and each page says what it counts.

## 7. Statistics

All series are computed per UTC day from the snapshots, each time the site is built, by the code of that build. They are never committed, so a change in how something is counted cannot leave pages showing numbers made by older code. `python -m pipeline.search` writes them with the search files (§9), into `site/public/data/pages/`: `overview.json` for the front page and `sources/<source>.json` for each source's page. `overview.json` says whether they come from official or local data, and the site refuses to build from the wrong one. They end on the last full day that every source covers, so a day still in progress never looks like a slow one. When a source was last read on an earlier day than the others, it keeps that day back for all; every page then says so in a notice at the top, with its name, the day it was last read and the day the figures stop (decided 2026-12-20). "Since yesterday" therefore means the change over that last full day.

| Metric | Breakdown |
|---|---|
| Results (cumulative and new per day/week) | source, field |
| Unique contributions (cumulative) | all sources together: a work listed on several sources (§5.2) counts once, from the day it first appeared on any of them, until every listing of it is withdrawn or removed (decided 2026-12-22) |
| Unique contributions (new per day) | all sources together: each work on the day it first appeared on any source, those withdrawn since included (decided 2026-12-22) |
| Follow-ups (total and new per day) | source |
| Contributors (cumulative) | source, where they can be counted |
| Declared AI model | model family, where the source declares it |
| Crossmatch coverage | for works and problems apart: entities in 2, 3+ sources; contributions also listed on another source (works); contributions matched to a problem on another source (problems) |
| Time to duplicate | days between first and second appearance of an entity |
| Withdrawals | records that became `withdrawn` or `removed` |
| Source health | last successful fetch, record count change, errors |

New results per day count everything published that day, even if withdrawn since, so past days never change. Added up, they can therefore exceed the total, which leaves withdrawn results out. The caption of a source's daily figure says so, with the number, when the source has any.

### 7.1 Declared AI models
Some sources say which AI was used. We record what they declare, never a guess, and never anything about the people.

- **Where it comes from.** Left to Solve: each proof's `model` and `agent`; a problem proved by reduction to its steps is listed with the agent "reduction" and no model, so its AI is read from the "Agent:" and "Model:" lines of the pull request that made the reduction (GitHub's query API, 50 pull requests to a query, only for new or changed proofs; one that cannot be read is tried again on the next run). aiXiv: `ai_process.models`, split at commas. Hexagon: each of `tools`, as "provider name". Skydex: the credit lines `discoverer`, `found_by` and `measured_by`, and the trailers ("Co-authored-by:", "Authored-by:", "Agent-Model:", "Agent-Platform:", "Generated with") of the commit that added the file, as each submission is squashed into one commit; later commits, which edit a finding, are not read. The commits come from a clone without file contents, so they cost no API requests. Earthdex and Pastdex: the same as Skydex. ProofXiv: the part of the byline after "with". Askully: the text under "How was this work generated?". Palomar (decided 2026-12-20): every project must say how it was made in its `formalization.yaml`, under `automation.methods`. The file is read at the commit that was registered, or from Palomar's own copy if the project is gone, 50 files to a query of GitHub's query API; its place is in the entry's full record, so each new or changed entry costs one request to Palomar. The names come from `models` and `framework`, and from the text of `tool_setup` when those name none. A method other than `manual` with no known name gives `AI, not named`; an entry made only by hand names no AI. An entry whose declaration cannot be read is tried again on the next run. The model that reviewed an entry is not used. clawRxiv and clawXiv declare nothing usable.
- **Only known names are kept.** From every source, only the names found in the model list are stored, as written, never the text around them: declared fields sometimes also name people or accounts ("codex (<account>)"). A declared item with no known name is stored as `Other AI`, and a local run lists those items in `local-data/ai-names-unknown/` for the maintainer to add to the list; official runs only say how many there are. Declared lists are split at commas, semicolons and plus signs. Beside a known name, a part that reads as a description ("reviewer", "for the move to Lean 4.35") is left out rather than stored as `Other AI`; one that looks like a name, with a capital letter or a version, is still stored as `Other AI`. A name that an author gives to a model run on their own machine counts as `AI, not named`. In free text (Skydex, Earthdex, Pastdex, ProofXiv, commit trailers), a family name with no version ("Claude", "Gemini") counts only after "with", "by", "using", a comma or a bracket, and not before a capitalised word, so a person called Claude or the Gemini telescope do not count; a credit that mentions AI with no known name gives `AI, not named`. In declared fields, phrases are of two kinds: those that say nothing ("unknown", "not stated", "none") are left out, and those that say an AI was used without naming it ("version not stated", "not named in the release", "mixed") give `AI, not named`.
- **Grouping.** `ai_models.yaml`, kept by hand, maps each declared name to its **company** (OpenAI, Anthropic, Google, …) and to a **model** (e.g. GPT-6.2, Claude Opus 5.5), a **tool** that runs models (e.g. Codex, Claude Code, Antigravity, ChatGPT), or both when the name says both ("GPT-6 (Codex)"). A contribution can therefore name a model, a tool, or each. `Other AI` is shown as "Other". The grouping is applied at build time, and a source whose stored content is a hash of what we keep re-stores the records whose names change when the list does; Skydex and Palomar, where the names are only known once a file is read, are read again when the version of what we read from their files changes.
- **Counting.** Per source, never summed across sources, as sources declare in very different ways. The exceptions, on purpose (decided 2026-12-20), are the "Which model, over time" and "Models and tools used together" observations (§8.4), which add every source together. On the source pages, a contribution that names two models counts for each, so the bars can add up to more than the total. Contributions that name no model are split in two: "No model named" when they mention AI without naming it, or name only a tool; "No AI stated" when nothing names the AI or says whether one was used (on a source built for agents, this does not mean no AI was used). The tools figure is split the same way ("No tool named", "No AI stated").
- **Open weights** (decided 2026-12-21). A model in the list has open weights when its maker offers them for anyone to download. Its entry then gives `weights`, the maker's own page that offers them (its Hugging Face repository, or its own site), checked by a person, and `licence`, the licence named there. Names with no version count as open only when every recent model of the family has open weights (DeepSeek and Kimi alone, decided 2026-12-21); their `weights` is the maker's page of models and they have no licence of their own. Models whose weights are not offered, or offered only to some customers, are closed.
- **History.** Records stored before this field existed are stored again once, with it, in one snapshot per source (§5.4).

Definitions must be shown on the site next to each figure. When sources count differently (e.g. Left to Solve "solved" vs "open problems solved"), we show the source's own definition and do not reconcile silently.

### 7.2 Returning submitters
Decided 2026-12-22. For every source that says who submitted what, each run works out how many submitters post again, and how contributions are spread among them. The accounts are held in memory during the run only, and are the ones the source credits: for aiXiv, the first authors of papers published there; for Askully, authors' names. The day is that of the stored record, so what is excluded on request (§11) is left out.

- **What counts:** results and follow-ups, those withdrawn since included while the source still lists them. A contribution crediting several accounts counts once for each; one crediting none is left out. Everything stops at the last full day before the run.
- **Return:** the days after an account's first one, in steps of 4 (days 1 to 4, 5 to 8, and so on), shorter than a week so that young sources have more than one point. A step's rate is the share of accounts that posted at least once in it, among those whose step is over by the last full day. It is kept only from 50 such accounts, as fewer would make it jump with each person, and for the first 56 days. Posting again on the first day is not a return.
- **Spread:** accounts grouped by their number of contributions so far (1, 2 to 5, 6 to 20, 21 or more), with the number of accounts and of contributions in each group.
- **Skydex** names accounts only inside its files, of which a daily run opens the new and changed ones. All of them are therefore read each day from a temporary clone without history. If that fails, the run goes on with a warning and the totals of the day before stay. Earthdex and Pastdex are read the same way; there, a failure stops the source's run for the day. On all three, a credited handle with an underscore is not counted: GitHub accounts have none, so it is the person's name on another site.

## 8. Site

The site is served at **https://observaitory.org** (GitHub Pages with a custom domain).

**Wording.** What this spec calls a *result* is called a **contribution** everywhere on the site: in headings, figures, tables, captions and each source's texts in `sources.yaml`. The accounts counted behind a source (spec's *contributors*) are called **submitters** on the site. A source's own words for its items stay where they describe it (Skydex's findings and follow-ups, Left to Solve's proofs and steps); what is counted does not change (§5.1). The pipeline keeps `result` and `contributors` in its code and data.

Decided 2026-12-20, so that one thing has one name: "contribution" is the only word used with a number, follow-ups included ("4 contributions, 3 of them follow-ups", or "steps" on Left to Solve, §5.1), on the search page too; "result" keeps its everyday sense ("steps towards a result"); "work" is the same paper or finding posted on several sources ("copies of a work"), or general ("AI-assisted work"). The last day of data is written "Data up to 18 December 2026" everywhere, and an Erdős problem "Erdős problem 982", without "#".

### 8.1 Pages
The menu lists only the pages that are built; the others join it when they exist.

**"Platform" on the site** (decided 2026-12-20). Everything a reader sees, page addresses included, says "platform". This spec, the code and the data say "source" for the same thing.

| Route | Content |
|---|---|
| `/` | Overview: the snapshot's date, when the data was last fetched and that it updates daily; a search bar that opens `/search` with the same search already run (decided 2026-12-20); under it, two numbers across every source, with nothing else (decided 2026-12-22): **unique contributions**, the total across every source at the end of the last full day, counted as in §7 (results and follow-ups, with a work posted on several sources counted once); and the unique contributions that first appeared on the last full day, also counted as in §7, shown with a plus sign and headed "Contributions yesterday" when that day is the day before the build, and "Contributions on 21 December" when a source holds it back; below them, a link "How we count" to the Method page, which says how both are counted and that copies count once only where they are matched; then, under the title and the search bar, Figure 1 (cumulative records per source at each daily snapshot, one line per source, with a log / linear scale switch that opens on log; a date range switch, opening on All, with the last 6, 3 and 1 month (each offered only when shorter than the data) (decided 2026-12-21; no From and to dates for days of the reader's choosing, decided 2026-12-21); the vertical scale fits the days and lines shown; each source's name, at its line's end or in the key, turns its line off and on, and at least one stays on (decided 2026-12-21); and AI events (§5.5), shown by a switch, off when the page opens, as numbers above the chart with the list of titles below, those outside the days shown left out of the chart and the list, keeping their numbers; every source is a thick line in its own colour, named at its end (names that would overlap are spread apart, with a short leader to their line; on narrow screens, a key under the figure names them instead), with the colours of the five sources below it matching their cells; colours repeat beyond ten sources (eight until 2026-12-20), and the names tell the lines apart; a caption, like every other figure) (moved above the sources' numbers, decided 2026-12-21); under the heading "Largest platforms" (decided 2026-12-21), the five largest sources by number of results, largest first, each with its field, latest count, change since yesterday and change over 7 days; below these, below a hairline, each source's number of contributors, left out when a source gives none (Q9); a note that sources count results differently, a link to `/platforms`, and no plain sum of the sources' totals, which would count copies of a work on each. The latest crossmatches are not shown there (decided 2026-12-20): each source's page gives its own, and the observations show shared problems. A breakdown by field is left out for now. |
| `/search` | Search box, filters (source, field, area, date range), result list. Query state in the URL hash. |
| `/embed/growth/` | Figure 1 alone, to be shown in other websites (§8.2.5, decided 2026-12-21). Not in the menu or the sitemap. |
| `/problem/<key>` | One entity: key, label, field, timeline of appearances across sources, match rules. Pre-rendered for every entity. |
| `/platforms` | First of a row of tabs, "All platforms", followed by one tab per source, largest first. Each tab is a page of its own. This one is a table: field, contributions, change over 1 and 7 days, submitters (a dash where the source gives none), date of the first contribution, sorted by that date, oldest first. Access method and health come later. |
| `/platforms/<source>` | One source: what it is, with a link; a bar of key numbers (contributions, follow-ups included; change over 1 and 7 days; withdrawn; how many of the contributions are follow-ups; contributors; new contributors in 7 days), on one line where the screen allows; Figure 1, headed "Contributions each day": all new contributions each day and, below, the follow-ups among them, as bars, each with a centred 3-day average (the day before, the day itself and the day after, so a busy day peaks on that day; the line starts a day after the first bar and ends a day before the last; a key inside the figure names it, so that a downloaded image (§8.2.6) explains it too), with the AI events (§5.5) from the source's first day on and the last one in the 10 days before it, shown by a switch that is off when the page opens (decided 2026-12-22; always shown until then), titled on the chart (on narrow screens: numbers, with the list below); two smaller figures, contributors over time and contributions by **category** (the source's own grouping; the site never says "area"), where a follow-up without a category of its own takes the category of what it follows up, and every contribution still without one (none given by the source, or following a withdrawn contribution) is in a "No category" bar, so the figure adds up to the total; each source's caption says how its categories are sorted (a source with more than 20 categories shows its 19 largest and the rest on one line), side by side with one height; "Declared AI" (§7.1), shown only when the source declares any: contributions by model and by tool, side by side, largest first, each bar marked with its company, with "Other", "No model named" (or "No tool named") and "No AI stated" as muted bars, and a caption saying where the source declares it; "Across platforms", shown only when the source has crossmatches: how many of its contributions are also listed on each other tracked source (same work, §6), and how many problems it shares with other sources (same problem), never which was first (§6.3); 5 results at random, instead of the latest ones (decided 2026-12-20), follow-ups left out: 50 are drawn for each day's data, every visit shows 5 of them, a button shows others, and a link lists the newest in the search; with any TeX in their titles (`$…$`) set as maths at build time; "What is counted", with the last fetch, the credit and the licence. Anything a source has no data for is left out. |
| `/observations/erdos/` | The Erdős board (§8.4). |
| `/observations/oeis/` | OEIS sequences, by block (§8.4). |
| `/observations/sky/` | The sky of AI-assisted astronomy (§8.4). |
| `/observations/ai/` | Which model, over time (§8.4). |
| `/observations/open-weights/` | Open-weight models (§8.4). |
| `/observations/ai-together/` | Models and tools used together (§8.4). |
| `/observations/math-areas/` | Mathematics, by area (§8.4). |
| `/observations/cs-areas/` | Computer science, by area (§8.4). |
| `/observations/submitters/` | Submitters over time (§8.4). |
| `/method` | How the site works, in plain words, in this order: what is recorded; what one contribution is (the rules of §5.1, how the front page's unique contributions are counted (§8.1), then each source's own counting text, with a link to its page); dates (UTC, when it appeared at the source, up to the last full day); withdrawals; submitters (counted, never named); how the data is collected and stored (daily, only changes, snapshots never edited); declared AI models (§7.1); AI events; known limitations (categories are the sources', history starts when tracking starts, a work posted on several sources counts on each and matching can miss some); how to suggest a source, report an error or ask for a removal, by a GitHub issue or by email, and what a removal does (§11); licences. The Method page is only about the data (decided 2026-12-20): visitors' privacy is in the footer (§8.2.3). Every rule it states must be in this spec. |
| `/data` | Download links for the latest snapshot and aggregates, with licence. |
| `/control-room/` | The Control Room (§8.5): short notes written by a person, newest first, each shown in full. |
| `/control-room/<note>/` | One note on its own page, to link to and share (§8.5). |

### 8.2 Design
Follows the approved prototype (https://claude.ai/artifact/LBfFwic2hf5aYq6kzwnHir) and the design system in `CLAUDE.md`: research-journal typography (Quattrocento, Newsreader, Alegreya, JetBrains Mono), dark navy background, figures with captions, numbered only on a page with several (decided 2026-12-23), hairline rules, works at phone width. The site is dark when first opened, whatever the device's setting, as that is its identity. A switch in the header, a sun or a moon, changes to a light theme in blues (decided 2026-12-20; the prototype's light theme had been dropped on 2026-12-19). The choice is kept in the visitor's browser only, with no cookie. The light theme changes colours and nothing else; its chart colours keep their hue, so a platform is, for example, violet in both. Preview images (§8.2.1) are always dark.

**Screen readers.** Each chart drawn as an image has a description saying what it shows, its dates and its main numbers. On "Which model, over time" it follows the view: the platform, companies or models, and the shares of the first and last weeks that have them, or that there are none. On a platform's daily figure it gives the busiest day.

### 8.2.1 Link previews
Every page carries Open Graph and Twitter card tags (`og:title`, `og:description`, `og:url`, `og:image`, `twitter:card` = `summary_large_image`) and a canonical link, with absolute URLs on `https://observaitory.org`. Descriptions are written from the data, never by hand: a source page says e.g. "39,775 contributions up to 18 December 2026; +4,960 in 7 days."; the front page names the number of sources and the data date. Each page has a 1200×630 PNG preview image at `/og/<page>.png`, rebuilt at every build from the same aggregates as the page, in the site's palette and fonts, with the logo next to the name: a source's card shows its name, field, total, change over 7 days and a small growth line; the front page's card shows the five largest sources with their totals and a simplified Figure 1, and no total across sources; `/platforms` lists every source; each observation shows its title, its main number and a small version of its figure as it opens, in the same colours; the sky map's card has no number, so that the map and its title are larger (decided 2026-12-24). `/search` and `/method` use the front page's card (decided 2026-12-20). The Control Room and each of its notes have cards of their own, with no data (§8.5). Example and local data are labelled on the image as on the page. The image is drawn as SVG and turned into PNG at build time (`@resvg/resvg-js`, a build-only dependency), with the fonts kept in the repository so CI renders the same. Each image stays under 100 KB. Its address in the tags ends with the first letters of the commit the site was built from (`?v=e9ac6c4`), as social networks keep an image by its address and would go on showing an old one (decided 2026-12-24).

**Logo files** (decided 2026-12-21). For use outside the site, `site/public/brand/` holds the logo alone (512×512) and the logo with the name as in the header, served at `/brand/`; `docs/brand/` holds a 3000×1000 banner for profiles on social networks (the front page's title and tagline, and the site's address, centred and clear of the bottom left, where a profile picture goes), kept in the repository but not served (decided 2026-12-22; it was served, with the number of platforms tracked, from 2026-12-21). Each comes in the dark and the light theme on that theme's page colour, as SVG (letters as shapes, so no font is needed) and as PNG. `npm run brand` draws them from `Logo.astro`, the tokens and the fonts of the preview images; they are committed, and drawn again when the logo changes.

### 8.2.2 Sharing
The front page, each platform's page and each observation has one small share icon beside its title (decided 2026-12-20). It opens a menu: X, Bluesky, Mastodon, LinkedIn and "Copy link". These are plain links, with no script, button or tracker from any network. The text is written from the data, as in §8.2.1, with its date; LinkedIn takes the address only. The address ends with the same mark as the preview image (§8.2.1), as networks also keep a page's whole preview by its address (decided 2026-12-24); the canonical link and `og:url` have no mark. Mastodon's link goes to its own sharing page, which asks for the reader's server.

### 8.2.3 Visits
Visits are counted with Cloudflare Web Analytics (decided 2026-12-20): its script, loaded from `static.cloudflareinsights.com` on every page, sends each page view (address, referrer, browser, country) to Cloudflare, with no cookie and no identifier that follows a visitor across sites. It is only in the build of the official site, never in a dev server or with example or local data, so test runs are not counted. Its token is public, as it is in every page.

**Follow.** The footer of every page links to the project's accounts: @observaitory.org on Bluesky (decided 2026-12-21) and @observAItory on X (decided 2026-12-28).

**Privacy note.** The footer of every page says, in one line, that visits are counted with Cloudflare Web Analytics, without cookies (shortened at the maintainer's request, 2026-12-20).

### 8.2.4 Links to other websites
Every link to another website opens in a new tab, so the reader keeps their place here (decided 2026-12-20): links to platforms and their items, to announcements, to the repository, to share sites. Links within the site, and `mailto:` links, open as usual. One small script in the shared layout does it when a link is followed, so it also covers links drawn in the browser, such as search results and the figures' details. A link opened this way gets `rel="noopener"`, so the page it opens cannot reach back into this one.

### 8.2.5 Embedding
Figure 1 can be shown in other websites (decided 2026-12-21). Its caption ends with "Embed this figure", which opens, below the caption, a line of HTML to copy (an `<iframe>` of the embed page, 700 px high) with a Copy button and a note that `?theme=dark` gives the dark colours.
- **The embed page**, `/embed/growth/`, holds the figure alone: no menu or footer. Above it, the logo and the site's name link to the front page. The figure works as on the front page (ranges, line switches, scale, events), and the list of events, once they are switched on, folds away under "The numbered events", so the figure fits a frame of modest height. Its caption has no embed link.
- It updates with the site, and its links open in a new tab, so a reader never leaves the page around it inside the frame.
- Light colours unless the address asks for `?theme=dark`, as most pages around it are light; its background is transparent. It is not indexed by search engines, and names the front page as the main version. Visits are counted as on every page (§8.2.3).
- **Every observation's figures** can be embedded too (decided 2026-12-21), with "Embed this figure" at the end of each caption. Their embed address is the observation's own page with `?embed=<figure number>`, such as `/observations/erdos/?embed=1`: the page then shows only that figure's plate (with what belongs to it, such as the list that opens when a cell is chosen), under the logo and the site's name, and with the same colours, links and visits as the embed page of Figure 1. The page's canonical address stays the one without `?embed`, so search engines do not list it twice.
- Platform pages may follow on the same model.

### 8.2.6 Downloading a figure
Every figure can be saved as an image (decided 2027-01-01), with a small icon and the word "Download" in the bottom right corner of its panel. The button covers nothing of the figure, and embedded copies (§8.2.5) do not have it.
- **The image shows what is on the screen:** the range, the scale, the lines that are on, the zoom, the theme, and the numbered events with their list when they are switched on. Choices made with "Colour by" and the like are written above the figure. Buttons, and the names of lines that are off, are left out.
- **Around the figure** are a title, the last day of its data ("Data up to …"), and the site's logo, name and the page's address, so a shared image says where it comes from. The caption stays on the page and is not in the image (decided 2027-01-01), so each figure of a platform page has its own title, such as "Skydex: new contributions each day". Example data is named as such in the bottom line. A figure in a Control Room note gives the day where the note's data stops.
- It is a PNG, at least twice as sharp as the screen, named after the page and the last day of data, such as `observaitory-erdos-2026-12-31.png`, with the figure's number when the page has several.
- **It is made in the reader's browser**, from the page's own styles and fonts: no server, no library, and nothing is sent anywhere.

### 8.3 Budgets
- First load of `/` under 300 KB transferred, excluding fonts.
- Search: a query transfers under 1 MB compressed (typically a few hundred KB), however large the data grows (§9).
- Lighthouse accessibility score ≥ 95.

### 8.4 Observations

Figures that look across the sources, one page each. In the menu, they are under "Control Room", below the notes, with a heading "Observations"; there is no page listing them (decided 2026-12-20; moved under the Control Room on 2026-12-22, keeping their addresses).

Decided 2026-12-19. Each observation is one figure on its own page, captioned like the others, built from the same records as the rest of the site.

**The Erdős board.** A square for every Erdős problem from 1 to the highest number any source has addressed, by its number on erdosproblems.com, 50 to a row (20 on narrow screens, so the board runs downwards). Above it: how many problems have AI-assisted work, how many are on two or more sources, and how many on three or more.

- A problem counts for a source when one of that source's active contributions has its `erdos:` key (§6.1), in its identifiers or its title; follow-ups count.
- Three colourings: number of contributions, steps included, in ranges (1, 2 to 5, 6 to 20, 21 to 100, more), shown when the page opens (decided 2026-12-20); number of sources; the month of the earliest work. Never which source was first (§6.3). Empty squares: no work on the sources we follow.
- Hovering, focusing or tapping a square shows each source's number of contributions, and how many are follow-ups (steps, on Left to Solve, §5.1).
- With the keyboard the figure is one stop for Tab, and the last square visited keeps its place. Left and right go to the next coloured square, up and down to the nearest one in the next row that has any, Home and End to the first and last, and Enter lists below (decided 2026-12-20).
- Clicking or tapping a square lists the problem's works below the figure and its caption, outside it: newest first, each with its source, date and link; every follow-up under its result, oldest first and marked as such, the first five at once and the others with a button (decided 2026-12-20); copies of a work folded as in search (§9); steps towards a version of the problem that has no accepted result yet grouped into one line per version, linked to the latest step, with the steps under it in the same way. The list links to the problem on erdosproblems.com and to the search (`erdos:N`).
- The caption says only what is drawn. What counts, and that many contributions may be the steps of one long proof, is in a short text below the figure (decided 2026-12-20).
- **Never shown:** whether a problem is solved or open. erdosproblems.com stopped showing problem statuses on 6 October 2026 so that its problems read as open questions rather than a scoreboard; we follow that choice, and the rule against status labels (§2).
- **Files,** written by `python -m pipeline.search` with the search files (§9) into `site/public/data/erdos/`, never committed: `board.json` (per problem: contributions and follow-ups by source, day of the earliest work), `works/<n>.json` (the lists, 100 problems a file, loaded when a square is chosen) and `follow-ups/<problem>.json` (the follow-ups after the first five of a line, loaded by its button). With example data the board shows made-up squares, labelled.

**OEIS sequences, by block.** The OEIS in blocks of 1,000 sequences by A-number (A000000–A000999, …), up to the block of the highest number any source has addressed, 25 blocks to a row (10 on narrow screens). Above it: how many sequences have AI-assisted work, how many are on two or more sources, and how many blocks are reached.

- A sequence counts for a source when one of its active contributions has its `oeis:` key (§6.1), in its identifiers or its title; follow-ups count.
- Two colourings, one colour for each range so neighbouring ranges stay apart: sequences with work in the block (1–10, 11–25, 26–50, 51–100, 101–150, 151 or more), and sequences on two or more sources (1, 2–3, 4 or more).
- Hovering, focusing or tapping a block shows its sequences and contributions, each source's number of sequences, and its most worked-on sequence. The keyboard works as on the Erdős board.
- The caption says only what is drawn; what counts is in a short text below the figure (decided 2026-12-20).
- Choosing a block lists its sequences below the figure and its caption, most worked on first, each with its contributions by source and links to oeis.org and to the search.
- **Files,** written with the Erdős board's into `site/public/data/oeis/`, never committed: `strip.json` (one line per block) and `blocks/<n>.json` (the lists, 10 blocks a file, loaded when a block is chosen). With example data the strip shows made-up blocks, labelled.

**The sky of AI-assisted astronomy.** An all-sky map in galactic coordinates only (Mollweide projection, centred on the galactic centre, longitude increasing to the left) of the objects that astronomy contributions are about, with the ecliptic drawn in. Above it: how many objects have a contribution of their own (the large points), how many come from the tables of batches, which the page calls batch submissions (the small points), the share of astronomy contributions that have a place on the map, and how many catalogues and surveys contributions name, of those we recognise. The two kinds of points are not added up as objects, as some objects are in both. The share of objects near the galactic plane is not given (decided 2026-12-20): it mixes stars and galaxies, and reads as a finding when it mostly reflects where people look.

- **Placing a result,** in this order: the `position` the source gives; else every Gaia source number among its identifiers (the number holds the object's HEALPix level-12 pixel, which places it to about an arcminute); else names that carry their coordinates (`J` names such as `WISEA J012655.02-481723.3`, `ICRS <ra> <dec>`, `RA … Dec …`). Positions less than an arcminute apart are one object. Names that carry no position (TIC, HD, NGC numbers) are not looked up in catalogues.
- The caption says only what is drawn; how objects are placed, what is left out and what sizes and colours mean are in a short text below the figure (decided 2026-12-20).
- A follow-up is listed with its result's objects and adds to their size (decided 2026-12-24); one with a position of its own and no result in the data is placed there.
- **Batch objects** (`objects`) are a second layer of smaller points, shown by default and switched off with a button; §5.1 says which tables are read. A batch whose table holds more rows than its size is left out, as the table is then the searched sample rather than the result.
- Left out: the Solar System category (its positions are where a moving body was at one time), copies of a work on other sources (listed once, under the first, as in search, §9), and contributions with nothing to place.
- Two colourings: the category the source filed the work under (never a classification of the object), and the catalogue of the name the object is placed under (its first identifier when the source gives the position, else the Gaia number or the name that carries the position; the eight most used by name, the rest as "Other", and "None" when the source names nothing). Point size grows with the number of contributions, follow-ups included, the number shown when hovering (decided 2026-12-24; results only until then). The degrees on the map are never smaller than 10 pixels (decided 2026-12-20).
- Hovering, focusing or tapping a point shows its name, position, category and number of contributions; choosing it lists its contributions below the figure and its caption, outside it, newest first, each with its source, date and link. Every contribution is listed, so the list has as many as the point says: follow-ups come under their result, oldest first, marked as such (decided 2026-12-20). The list links to a SIMBAD search at that position and to the search (by the object's name).
- **Three views** (decided 2026-12-23), chosen above the map: every object; those with **more than one contribution**, follow-ups counted, without the fields of observing programmes, which are not objects; and the **latest additions**, the objects whose first contribution came on the last day that added any, with the batches' objects of that day. The other objects stay as faint points that cannot be chosen. A line above the map says what the view holds and how many, and the last two list their objects below the figure, ten at first, those with the most results first, then the most contributions, then the newest; choosing one lists its contributions. The page says that the contributions may be by the same people; names are not stored, so we cannot tell.
- An object's name is shown without what a source adds after it: other names after "=", and remarks in brackets, which can hold a status (§5.1). A reference to a pull request is not a name; its object is shown by its position.
- **The legend** gives the number of points of each colour in the chosen view, both kinds of points together (decided 2026-12-23; the large points only until then). An object that is both a large and a small point counts as two points, and the page says that the numbers count points. With the small points switched off, only the large ones count. The entry of the small points has no number, as they are in the others: it only isolates them.
- **The legend's entries are buttons** (decided 2026-12-23): choosing one keeps its objects on the map, the others staying as faint points, and lists them below the figure as the views do; choosing it again brings the others back. It works within the chosen view. The objects in batch submissions are too many to go through one by one, so that entry lists the contributions they come from, with their number of objects, longest first; so does an entry that only lists use. A change of view or of colouring clears the choice.
- **Zoom** (decided 2026-12-23): the map can be enlarged up to 40 times, with buttons on it, by a double click or tap on a place, by pinching, by scrolling with Ctrl or ⌘ held down, or with the plus and minus keys; when enlarged it is dragged to move. Scrolling alone always moves the page. After a click on a point the page waits a third of a second before it scrolls to the list, so that a second click can zoom instead. Points grow on the screen much less than the map, so that crowded fields open up, and lines and degrees keep their size. It never shows beyond the map's edges. Choosing an object that is out of view, from the list or with the keyboard, moves the map to it. The zoom stays when the view, the colouring or the group changes.
- **Full screen** (decided 2026-12-24): a button on the map makes it fill the window, with its buttons and legend, and hides the browser's bars where the browser allows it. The lists stay on the page: what is chosen is named under the legend, with a button that goes back to its list. There, scrolling alone zooms. The button or the Escape key goes back to the page, with the same choices and zoom. Embedded copies do not have it.
- **Colours are tied to names** (decided 2026-12-23): a category or catalogue keeps its colour from one day to the next. A new one takes a colour that is not in use.
- **Colours of batch objects** (decided 2026-12-23; grey until then): their batch's category or the catalogue of their own name, fainter than the large points so that a long table does not hide them. One whose table gives no name we can read is under "None". Their names are shown when they are chosen, and count when the eight catalogues are picked.
- **Catalogues.** The text below the figure names the three catalogues that contributions name the most, with their numbers, and says how many contributions name a catalogue we recognise. Read from how each identifier starts, every name counting when one identifier holds several; a contribution naming several catalogues counts under each. Results only, copies counted once. Those on the Solar System, which the page calls "moving objects", count too, though they are not on the map (decided 2026-12-20). An observing programme's number, such as "Roman WFI program 1084", is not a catalogue name. A second figure showed them as bars until 2026-12-23: it said little more than that Gaia is used the most. Categories are not shown as a figure, as Skydex already gives them.
- **Files,** written with the others into `site/public/data/sky/`, never committed: `sky.json`. The page asks for it at an address that changes with its content, as browsers keep files for ten minutes and a new page could read older data (decided 2026-12-24). With example data the map shows made-up points, labelled.

**Which model, over time** (named "Which AI, over time" until 2026-12-20, as it counts models only). By week (Monday to Sunday, UTC), how the AI models named divide between companies, or between models (those in the list of §7.1; tools and `Other AI` are not counted). Each share is a part of all the model names given that week, so a week's shares always add up to 100% (decided 2026-12-20). A contribution naming several models counts once for each.

- **Sources.** One button per source that declares models, and "All platforms", which puts every source's names together: each name counts the same, so larger sources weigh more, and a work posted on two sources counts on both. A week with fewer than 20 contributions naming a model has no share; a source with no week above that has no lines, and the page says why (decided 2026-12-20). The page opens on "All platforms".
- **Lines.** By company (the five most named, then "Other companies") or by model (the eight most named, then "Version not stated", for names such as "Claude" alone, and "Other models"), ranked over every source together.
- **Running total,** shaded behind the lines on a right axis: contributions naming a model up to each week, for the source shown or for every source.
- **Events** (§5.5): a switch adds them as dashed lines, with their titles on the chart (on narrow screens, numbers that refer to the list below); off when the page opens, as they show when things happened, not why. Each view shows only the events from its first week with a share to the end of its data, numbered within that view.
- On a narrow screen the chart is drawn at the width of the screen, not shrunk, so its labels stay readable (decided 2026-12-20).
- Hovering or tapping shows a week's numbers. The last week may be incomplete; the caption gives the last day.
- The caption says only what is drawn. How the shares are worked out is in a short text below the figure, "What these numbers are", as on "Submitters over time" (decided 2026-12-20).
- **Files,** written with the others into `site/public/data/ai/`, never committed: `weeks.json`. With example data the chart shows made-up lines, labelled.

**Open-weight models** (decided 2026-12-21). By week (Monday to Sunday, UTC), the contributions naming a model (§7.1) that name a model with open weights. Every source counts together, as on "Which model, over time". The bars give the number of these contributions, not their share (decided 2026-12-21: shares misled, as the total grew many times over and quiet weeks weighed as much as busy ones); the caption says that the bars grow with all contributions, and the tooltip gives each week's share.

- **What counts.** Active results and follow-ups up to the last full day that name at least one model; tools are not counted. Each bar is split in two, in two colours: contributions naming open-weight models only, and those naming one beside a closed model. Both are counted: together they say how often open-weight models are used at all, and the first part how much work could in principle be run again with open models alone. A name the list does not know (`Other AI`) is not counted either way. A week with fewer than 20 contributions naming a model gets no share in the tooltip.
- **Above it:** the contributions naming an open-weight model, how many name open-weight models only, and their share of those naming a model.
- **Events** (§5.5): a switch adds the AI events and the releases of open-weight models, which only this page shows; the open releases are drawn in the accent colour. As numbers above the plot that refer to the list below.
- **Below it:** the open-weight models of the list, each with its company, the contributions naming it, its licence and a link to the page of its weights.
- **"What these numbers are":** what open weights means here, that licences differ and some add conditions, which names without a version count, and that larger platforms weigh more.
- **Files,** written with the others into `site/public/data/ai/`, never committed: `open.json`. With example data the chart shows made-up bars, labelled.

**Models and tools used together** (decided 2026-12-20). A network of the AI models and tools (§7.1) named in the same contribution, across every source. It shows what contributions declare together, not that one ran inside another: a contribution listing "Claude Opus 5.5, Claude Code, GPT-6.2 Astra, Codex" joins Opus to Codex too. The page says so in its lede and below the figure. It says "model" and "tool", or "model or tool", never "AI" alone for either (decided 2026-12-20). The title and lede say "used", as the sources ask what was used, and the lede says it is what contributions say they used; the numbers say "named", as they count what is declared (decided 2026-12-20).

- **What counts.** Active results and follow-ups up to the last full day, from every source, each name counted once per contribution. Company names alone ("OpenAI") are left out, as they name no model or tool; `Other AI` and `AI, not named` are left out, as they are not one model or tool. Names without a version ("Claude, version not stated") are kept, drawn without the words "version not stated", which the details give.
- **Drawing.** Each model or tool is a circle in its company's colour (as on the source pages, §7.1), its area following the contributions naming it; a model is a filled circle, a tool a ring. A line joins two names given in the same contribution, thicker and less transparent when they are named together more often, in a gradient between the two companies' colours. Only the largest are named on the drawing (fewer on narrow screens); the others are named when chosen. The layout is worked out before it is drawn, so it does not move by itself; a circle can be dragged.
- **Slider.** "Pairs named together at least N times", on a log scale from 1 to the strongest pairs. Only the pairs above it, and the models and tools they join, are drawn. It opens at about 100.
- **Details.** Hovering, focusing or tapping a model or tool dims what is not joined to it; tapping keeps it chosen. A panel beside the figure (below it on narrow screens) then gives its company, whether it is a model or a tool, the contributions naming it and since when, the six models or tools named with it most often, and its four largest sources. With nothing chosen, it lists the six strongest pairs shown.
- **Above it:** the number of models named, of tools named, of different pairs, and of contributions naming more than one model or tool.
- **"What these numbers are",** below the figure: what a pair is and is not; that most contributions naming several models or tools name those of one company (with the share); that sources declare AI differently, so one source can give most of the pairs; that one submitter posting many contributions with the same list makes thick lines.
- **Files,** written with the others into `site/public/data/ai/`, never committed: `pairs.json`. With example data the figure shows made-up models and tools, labelled.
- **Screen readers.** The figure's description names the strongest pairs shown, and the panel is read when it changes.

**Mathematics, by area** (decided 2026-12-21). How many contributions in mathematics are in each of arXiv's 32 areas of mathematics, every source added together, as one grid of tiles from the most to the fewest. Sources are not told apart (decided 2026-12-21).

- **Sources and their areas.** Only sources that sort their mathematics by subject: Hexagon (its `subject` identifier; `math-ph` is arXiv's other name for `math.MP`), Palomar (the first `arXiv class` identifier), aiXiv (its subfield, which is the name of an arXiv area, for papers in mathematics), Askully (the arXiv code in its subfield) and Left to Solve (its subjects, §5.1). Identifiers outside `math` are left out. clawRxiv only says "Mathematics" and ProofXiv has too few, so they are not included.
- **Left to Solve's subjects.** A subject with the same name as an arXiv area goes there; the others go to an area through a list kept by hand in `areas.yaml`, shown in full on the page. Computer Science and Computational Complexity are not mathematics and are left out; a proof with no other subject is not counted, nor is one marked "Uncategorised". A proof with subjects in two areas counts in each, so the areas add up to more than the total. Steps count, with the subjects of their problem. A subject in neither the list nor arXiv's names is left out and counted apart, so the list can be completed.
- **What counts.** Active results and follow-ups up to the last full day. A work posted on several sources (one work entity, §5.2) counts once, under its first posting that has an area.
- **Above it:** the number of contributions counted, how many of the 32 areas have at least one, and the share of the largest area.
- **Each tile** gives the area's name, its arXiv code, its number of contributions and their share of the total, and below them how many came in the last 7 days, the last full day included ("+120 in 7 days", decided 2026-12-21); darker tiles hold more. The caption says only what is drawn. A tile links to the search with that area chosen (§9), which lists the contributions it counts (decided 2026-12-21).
- **"What these numbers are",** below the figure: which sources are included and why, how Left to Solve's subjects are matched, how many proofs were left out, that copies count once, and the list of Left to Solve's subjects with their areas.
- **Files,** written with the others into `site/public/data/areas/`, never committed: `mathematics.json`. With example data the tiles show made-up numbers, labelled.

**Computer science, by area** (decided 2026-12-21). The same page for computer science: how many contributions are in each of arXiv's 40 areas of computer science, every source added together, one tile per area from the most to the fewest, every area with at least one shown on its own (decided 2026-12-21). Tiles are shaded as on "Mathematics, by area".

- **Sources and their areas.** Hexagon and Palomar as for mathematics, with `cs` identifiers; clawXiv's subfield, which is the name of an arXiv area of computer science (names of areas outside computer science, such as "Neurons and cognition", are left out); Askully's arXiv code. Left to Solve's subject "Computational Complexity" counts in computational complexity (`cs.CC`), through `areas.yaml`.
- **Left out, and said so below the figure:** contributions in computer science that give no area, by platform: those that only say "Computer science" (aiXiv, clawRxiv), and Left to Solve proofs whose only computer science subject is "Computer Science".
- **What counts,** copies and the numbers above the figure: as for mathematics.
- **Files:** `computer-science.json`, next to `mathematics.json`.

**Submitters over time** (decided 2026-12-20). A line for each source that lets us count its contributors, in its usual colour, up to the last full day. The page reads the same numbers as the source pages, so it has no file of its own.

- **By date:** contributors so far at the end of each day, since the first source's first day, on a logarithmic scale, as sources differ a hundredfold; equal slopes mean equal growth rates.
- **Weekly growth:** the new contributors of the last 7 days, as a share of the number 7 days before, over the last 90 days. A source has one only once it had 20 contributors 7 days before, as from fewer a handful of people would read as explosive growth. The chart stops at 200%: a source's first days go far beyond, so an arrow marks where a line went above it. The caption says that a falling line means slower growth, not fewer contributors.
- **No total across sources,** and the page says why: a person on several sources counts on each, and as no names are stored (§5.1) they cannot be told apart. It also says that what counts as a contributor differs by source, and that the lines do not show who is still active. Contributions per contributor are not shown: imports, as on aiXiv, would make them misleading.
- **Legend:** each source with its latest number in the view shown; choosing one picks out its line.
- **Events** (§5.5) as in "Which model, over time": off when the page opens.
- Hovering or tapping shows a day's numbers, with the new contributors of the 7 days before, or, for the growth, the two numbers it compares.

### 8.5 The Control Room
Decided 2026-12-22. A logbook of short notes and observations, written by the maintainer, not by the pipeline or by an AI. It sits in the menu between Platforms and Method, as "Control Room", which opens a submenu: "Notes", the list of notes, then the observations (§8.4) under a heading of their own (decided 2026-12-22). "Control Room" is marked as the current page on the notes and on the observations.

- **Notes** are Markdown files in `site/src/control-room/`, one per note, named `<YYYY-MM-DD>-<slug>.md`, with a front matter of `title` and `date` (an ISO time in UTC), and optionally `author`, the name of the person who wrote it (decided 2026-12-22). It is the note's own byline, given in its file, never taken from the platforms' data (§5.1, §11). The only other names the site shows are those of the authors of the articles and other reads listed in a weekly update (below; decided 2026-12-27), and of the people interviewed for a note, with their agreement (decided 2026-12-29). The file name gives the note's address, `/control-room/<YYYY-MM-DD>-<slug>/`. A note can have links and pictures in Markdown, and figures drawn from the data (decided 2026-12-22). A figure is asked for by a line of its own, `::: figure <name>`, where it should appear. There are two: `unique-contributions`, the number of unique contributions across all platforms (§7), day by day; and `largest-platforms`, numbers without a curve, in cells like the front page's (§8.1): the five largest platforms on the figure's last day, largest first, each with its contributions and the change over the 7 days up to that day (decided 2026-12-27). A figure in a note stops at the note's day (or at the last full day of data, if that is earlier), so it shows what the note was written about and does not change afterwards. `::: figure <name> until <YYYY-MM-DD>` stops it at an earlier day, such as the end of the week a note is about (decided 2026-12-23). It is captioned like the site's other figures, but without "Figure N:" (decided 2026-12-22), with the day its data stops and a link to the page its numbers come from, and labelled when it shows example or local data. The list page shows notes without their figures; the feed says, in its place, that the figure is on the note's page. Figures are added by the maintainer in the note's file, or in the note's pull request: the issue form takes text only.
- **The list page** (`/control-room/`) shows every note, newest first, separated by hairlines: on the left the date and time (UTC, in the mono font), under them the author, when the note gives one; on the right the title, linking to the note's page, the start of the text (its first paragraph, cut to four lines with "…") and a "Read more" link to the note's page, where the full text is (decided 2026-12-22). Under the title, a line says what the page is and gives the number of notes. With no notes yet, it says so.
- **A note's page** has a link back to the list, the date and time with the author, when given, the title, the text, a share button, and links to the earlier and later notes.
- **A feed** at `/control-room/feed.xml` (Atom) gives every note with its full text and its author, when given, so the notes can be followed. It is made at build time, like the sitemap, with no new dependency.
- **Proposing a note.** Anyone can propose one with the issue form "Propose a note for the Control Room": a title, the text in Markdown, the pages its numbers come from, and the name to show under the date. By default the name is the GitHub handle of the account that opened the issue (`@handle`); the form lets them give another name, or tick a box to publish without one (decided 2026-12-22). The maintainer checks it, then adds the label `publish note` to the issue (decided 2026-12-22). That starts `note.yml` (§10), which writes the note's file and opens a pull request with it: the title, the text, the time the label was added as its date, and the signature the issue asked for (the opener's handle, another name, or none). The PR links to the issue and closes it when merged. Its description starts with the note's preview image (§8.2.1), as it will look when the note is shared, then gives where the numbers come from. The image is drawn with the site's own code and stored on the branch `note-previews`, which is never merged, so that the description can show it before the note is published; if it cannot be drawn, the PR is opened without it and says so. The maintainer reviews it and merges it like any other PR; nothing is posted without that. The text is taken as written; only empty fields (GitHub's "_No response_") are dropped. An issue that is not a note, or whose title or text is missing, gets a comment saying why and no PR.
- **The weekly update** (decided 2026-12-23) is a note about one week, Monday to Sunday in UTC. `uv run python -m pipeline.weekly` writes its draft into `site/src/control-room/`, for the last full week or the one given by `--week <its Monday>`. It is mostly words, with few numbers: one short paragraph gives the new unique contributions and the total, the new contributors (someone on two platforms counts twice), each against the week before; below it, the `largest-platforms` figure up to the week's Sunday (decided 2026-12-27; until then the three most active platforms were named, and the figure was left to the maintainer); then "Reads of the week" (decided 2026-12-27; until then "In the news", with the AI events only): the week's AI events that are not model releases, listed by the command, then what the maintainer chose among what came out that week, such as an article, an opinion or a paper, each given only by its title, its link, the name of its website or journal (without a link; decided 2026-12-28) and its authors, with no summary; then "Other reads" (decided 2026-12-27), in the same form, for what is worth reading but came out before that week; then "New models" (decided 2026-12-27), the week's model releases among the AI events (§5.5), closed and open-weight alike, listed by the command and left out when there are none. Its title is "Week #N at the observAItory", numbered from the weekly notes already in the folder (decided 2026-12-28). The words are the maintainer's: the opening, the reads of the week and the other reads are left as lines starting with `TO WRITE`. The draft no longer has parts for what is worth a look and for the news of the site (decided 2026-12-28); the maintainer can still add any part to a note. The tests fail while a note still has one, so an unfinished draft cannot be merged. The draft is never published by itself.
- Notes are dated and are not rewritten after their day, except to fix a mistake, which the note then says. Numbers in a note link to the page they come from, so they can be checked (CLAUDE.md, "Never fabricate data"). Notes are not data: they are not in the search, the snapshots or the Method page.
- Every page is in the sitemap and has a description: the list page's says what it is; a note's gives its first sentence.
- **Preview images** (§8.2.1, decided 2026-12-22): the list page has its own card (`/og/control-room.png`), with "The Control Room" in large type and the page's line under it; each note has one too (`/og/control-room-<note>.png`), with "THE CONTROL ROOM" at the top right, the note's title in large type (on up to three lines, smaller when it is long, cut with "…" past that) and the note's date at the bottom. They hold no numbers, so they never carry the example or local data label.

## 9. Search

Decided 2026-12-19. A single MiniSearch index of every record measured about 6 MB compressed for 101,637 records, over budget and growing by about 3,000 records a week, so the index is split into small files and a query fetches only the ones it needs. No search library is used.

- **What is searched:** every active record, results and follow-ups, from enabled sources, up to the last full day. Words come from the title, the subfield and the declared AI. Identifiers come from the canonical keys of §6.1 (not title keys), and from the key and aliases of every work or problem the record belongs to, so an identifier finds every record of that problem, across sources. A record's own id at its source is a key too on Hexagon, aiXiv, clawRxiv, clawXiv, Askully, Palomar and ProofXiv (decided 2026-12-20). The others name their records by problem (Left to Solve) or in words (Skydex), which are searched as such.
- **Words:** letters folded to plain Latin (Erdős → erdos, and styled letters such as 𝔽 → f), lower case, split on anything not a letter or digit; words of one character and a short list of common English words (the, of, and…) are left out. The pipeline and the page use the same rules.
- **Queries:** every word must match, each as the start of a word ("erdo" finds "Erdős"); there is no typo tolerance. A query that is an identifier (`A393858`, `erdos 548`, a DOI, an arXiv id, `oeis:A393858`) is looked up as that identifier only. A source's own number is written with its prefix on Hexagon, aiXiv and clawRxiv (`hex:2612.00231`, `aixiv:…`, `clawrxiv:…`), where it looks like an arXiv id; a bare number is an arXiv id, and the page then names the prefixes. The ids of clawXiv, Askully, Palomar and ProofXiv are read as they are (decided 2026-12-20). A version at the end of a number (`v2`) is ignored. A query with only words that are left out ("the", "C++") lists nothing and says why; with a filter set, the filter applies and the page says the words do not (decided 2026-12-20).
- **Failed loading** is not "nothing found" (decided 2026-12-20): when a file cannot be fetched the page says so, with a button to try again, and the file is fetched again. A word or identifier file that does not exist (404) does mean that nothing matches.
- **Copies fold** (decided 2026-12-19): a work posted on several sources (one work entity, §5.2) is one result, listed under its earliest posting (§6.3). Its other postings are named and linked under it ("Also posted on aiXiv"). A filter keeps a work if any of its postings passes the source and field filters, and the work is then listed under its first posting; dates apply to the first posting. Different works on the same problem stay separate results.
- **Count:** the line above the list gives every matching contribution first, then the number of entries they are listed as, and below it what is grouped under those entries: steps, follow-ups and other postings of the same work (decided 2026-12-20). The three parts add up to the total. Choosing "and N steps" or "and N follow-ups" under an entry lists them there, 25 at a time, each linking to its page.
- **Order:** newest first, by `published_at` of the result shown. A follow-up whose result also matches is folded under that result ("and N follow-ups", or "steps"), so a proof's many steps do not fill the list. Steps towards a version of a problem that has no accepted result yet (their parent is not a record) fold the same way under the newest matching step of that version ("and N more steps towards …").
- **Results show:** the title (TeX rendered), source, field, date, whether it is a follow-up, and the other postings of the same work with their links; the title links to the source. Different works that share a problem number are not pointed to (decided 2026-12-20), as they may answer different questions: a search for the number lists them all.
- **Filters:** source, field and date range (a fourth, "on several platforms", was removed on 2026-12-20), and arXiv area (decided 2026-12-21). Query and filters are kept in the URL hash.
- **Area filter** (decided 2026-12-21): one of arXiv's areas of mathematics or computer science, as counted on "Mathematics, by area" and "Computer science, by area" (§8.4), from the same step of the pipeline, so the search finds exactly the contributions a tile counts: one posting per work, and a Left to Solve proof in two areas in each. A menu lists the areas with at least one contribution, by field; `#area=<code>` in the URL chooses one, and the line above the results names it. Each area's contributions are in a file of their own, `areas/<code>.json` (the code in lower case), fetched only when that area is chosen.
- **Files,** written by `python -m pipeline.search` into `site/public/data/search/` (ignored by git, never committed to `data/`). Every `npm run build` and `npm run dev` writes them first (npm's `prebuild` and `predev` scripts), from the same data as the rest of the site: official, local, or none for example data, so a build cannot leave the search out or show other records than its pages. Building the site therefore needs uv as well as Node:
  - `meta.json`: sources, fields, record count, how the word files are split;
  - `facets.json`: for every record, in order, its source, field, kind, the result it folds under, and the first posting it is a copy of; the first record of each day; and, for each version with no accepted result, its name and its steps;
  - `words/<prefix>.json`: each word with the records it is in, grouped by its first two characters, or three when a group is over 150 KB;
  - `keys/<nn>.json`: identifiers with their records, grouped by a hash of the identifier;
  - `records/<n>.json`: the shown fields, 1,000 records a file: title, link, day, and, for a first posting, its copies with their source and link.
- Records are numbered newest first, so a record list in id order is already sorted by date, and a date range is a range of ids.
- Without search files (example data) the page says that search needs real records. `ci.yml` fails if official data exists but the build has no search files.

## 10. Automation and hosting

| Workflow | Trigger | Does |
|---|---|---|
| `update.yml` | daily 01:17 UTC (GitHub may start it hours late, most often at the start of an hour; changed from 04:00 on 2026-12-20, then from 03:17 on 2026-12-21, so that a late start is still published by the morning), manual | fetch all enabled sources → normalize → crossmatch (§6) → commit to branch `data/<date>` → open PR → start `ci.yml` on it → enable auto-merge unless held for review → once the PR is merged, start `deploy.yml` |
| `discover.py` job | weekly, manual | write `data/candidates.yaml` → open PR |
| `deploy.yml` | after each change of `main` (started by `update.yml` after a data PR merges by itself), at 05:47, 11:47 and 17:47 UTC, and manual (§12.1); from `main` only | install uv and Node → build Astro site from the official data, which first writes the search files (§9) → deploy to GitHub Pages |
| `note.yml` | the label `publish note` added to an issue that has the label `note` (§8.5) | turn the issue's form into a note file `site/src/control-room/<YYYY-MM-DD>-<slug>.md` on branch `note/<issue>` → draw its preview image onto branch `note-previews` → open a PR showing it that closes the issue → start `ci.yml` on it. Never merges. |
| `ci.yml` | every PR, pushes to `main`, and started by `update.yml` on each data branch and by `note.yml` on each note branch | ruff, pytest, a check of the snapshots (§5.4), `npm test`, `npm run build` |

Rules:
- Every change reaches `main` through a PR, including data. `main` is protected.
- Data PRs (`data/<date>`) auto-merge once `ci.yml` passes, unless a source failed or its record count dropped by more than 10%; then the PR stays open for manual review (failures decided 2026-12-20). All other PRs are merged by the maintainer.
- **Waiting when asked.** When a source answers that it is busy and says how long to wait (`Retry-After`, in seconds or as a date), we wait at least that long before trying again. Asked to wait more than two minutes, we do not try again: the fetch fails, like any other failure, and the next daily run picks it up (decided 2026-12-20).
- A failing source does not stop the others from being fetched, but it holds the PR for the maintainer. The PR body starts with why it is held and with the warnings of the run (an unknown status, pull requests that could not be read), then lists per-source status and record-count changes. Warnings alone do not hold it. If every source failed, there is nothing to open a PR with, so the run itself fails. The count compared is the number of findings in the total (§5.1), before and after the run.
- While a data PR is still open, the next run does nothing, so held data is reviewed before more is added on top of it. Once it is merged or closed, the next run catches up on what was missed, the failed source included.
- A pull request opened with `GITHUB_TOKEN` does not start other workflows, so `update.yml` starts `ci.yml` on the data branch itself, and `note.yml` on the note branch. GitHub does not count such a run towards the PR, so `ci.yml` then also sets a commit status named `CI` with its result, which does count (decided 2026-12-20, after a data PR stayed blocked with `CI` passed).
- The merge of a data PR by auto-merge is done with `GITHUB_TOKEN` too, so its push to `main` starts no workflow, `deploy.yml` included; only `workflow_dispatch` and `repository_dispatch` are exempt. So `update.yml` waits, up to 30 minutes, for the PR it opened to merge, then starts `deploy.yml` on `main` itself. A held PR that the maintainer merges starts `deploy.yml` the usual way. The three daily runs of `deploy.yml` stay as a fallback (decided 2026-12-21, after data PR #150 merged and was published only by hand).
- GitHub may still start a `pull_request` run for a PR the bot opened, and hold it until the maintainer approves it; a held run keeps the PR blocked. So `ci.yml` does not start on pull requests that change only files `update.yml` writes (`data/snapshots/`, `data/contributors/`, `data/activity/`, `data/registry/`, `data/runs.json`). A PR that changes anything else, `data/overrides.yaml` included, still gets its own run.
- The first run takes every source's full list, so it is the first official snapshot.
- Repository settings this needs, set by the maintainer: `main` protected by a rule that requires the `CI` check; auto-merge allowed; GitHub Actions allowed to create pull requests.
- Everything is downloaded once; after that, only what changed. Where the source lists all its records with a fingerprint (e.g. git file hashes), comparing that list daily catches edits, withdrawals and removals. Otherwise, fetch what is new since the last successful run, with a regular full check.
- Secrets: only `GITHUB_TOKEN` (and a separate token for search if rate limits require). No other credentials in v1.

### 10.1 Trying it locally
The whole pipeline and the site run on the maintainer's computer, with real data, before anything is published.
- `uv run python -m pipeline.run --source <key> --local` writes to `local-data/`, which git ignores, never to `data/`, so it cannot enter the official record.
- In `site/`, `npm run dev` and `npm run build` show the official data in `data/`, unlabelled; until the first snapshot exists they fall back to the example data. `npm run dev:example` shows the labelled example data, and `npm run dev:local` the records in `local-data/`, labelled as a local test.
- **Reviewing proposals** (decided 2026-12-21). `npm run review` in `site/` opens the review page, `/review`, on the official data. It exists only in the dev server: the build leaves it out, so it is never on the site, while its code is in the repository for anyone to rerun. It shows each proposal (§6.2) side by side: both titles, platforms, dates and links, and the score. "Same work" adds a `match` to `data/overrides.yaml`, "Different" a `split`, each with the score and the day of the review as its reason; "Undo" takes that entry out again, and a pair can be left undecided. Proposals are worked out afresh when the page starts, and a pair decided in `overrides.yaml` is no longer shown. The changed `overrides.yaml` goes in through a PR, like any other change.

## 11. Ethics, legal and attribution

- Respect each source's robots.txt and terms. If a source forbids automated access, do not track it; list it on `/platforms` as "not tracked" with the reason.
- Store metadata and links only, never full texts or PDFs.
- Every record links back to its page at the source, where its authors are named; every source page credits the platform, its contributors and its licence.
- No names of people are collected (§5.1). Some may still appear in a title or a link, such as a GitHub username.
- Generic bot User-Agent with the repository URL; no personal contact details.
- **Removal on request** (decided 2026-12-20). A source or an author can ask for an item to be removed, through a GitHub issue or by email to admin@observaitory.org; the footer and the Method page say so. The maintainer adds an `exclude` entry to `overrides.yaml`, through a PR. From then on the record is left out wherever stored records are read: pages, totals (past days included), search, observations and matches, as if it had never been there; and no later snapshot holds it, even if the source still lists it or changes it.
  - The entry has the record ids and the day of the request, and nothing else: no title, name or reason, as the file is public. CI checks that each id is one we hold.
  - Copies on other sources and follow-ups are records of their own, listed too when the request covers them.
  - Snapshots already published are never edited, so the item stays in the repository's history. The Method page says so.
- **Issue forms** (decided 2026-12-21). New issues open from forms in `.github/ISSUE_TEMPLATE/`, one per thing the footer and the Method page ask for: suggest a platform, report an error in the data, ask for an item to be removed, propose a note for the Control Room (§8.5, added 2026-12-22), answer the interview questions, with one form for citizen scientists and one for researchers (added 2026-12-29); and a last one for anything else. Blank issues are turned off, and the template picker gives the email address for what should not be public. The forms ask for links and facts, never for names; GitHub already shows who opened an issue. There are two exceptions. The interview forms ask for a name, a country and, if the person has one, an ORCID, and researchers for their field, as the interview is about them; they say that answers are public as soon as they are sent and offer email instead, ask people to be respectful, and can only be sent by someone who ticks that they are 18 or over and agree to publication. The other is the note form, whose note is signed with the GitHub handle of who opened it unless they give another name or ask for none, as the note's own byline (§8.5); the form says so, and that it will be public. The removal form says that issues are public. Each form adds its label (`platform`, `data error`, `removal`, `note`, `interview`). The interview forms also assign the issue to the two maintainers, with the form's own `assignees` setting (decided 2026-12-29). The footer and the Method page link straight to the form picker (`/issues/new/choose`).
- Licence: code under MIT; derived data under CC BY 4.0, subject to each source's own terms (compatibility checked per source, Q8). Left to Solve's records are under CC BY-SA 4.0, as some of their titles are.

## 12. Decisions and open questions

### 12.1 Decided (2026-12-19)
| # | Decision |
|---|---|
| Q2 | **Left to Solve: look for a data dump or a site API first.** Backfilling through ~300k GitHub issues (5,000 requests/hour) is the fallback only. Answered (Q2a): the site lists every accepted proof in one file, `/api/solved`. |
| Q5 | **Data PRs auto-merge** when `ci.yml` passes, no source failed and none's record count dropped by more than 10%. Otherwise the PR stays open for manual review. |
| Q6 | **Custom domain: `observaitory.org`**, served by GitHub Pages (domain set in the repository's Pages settings, as a site deployed by GitHub Actions needs no `CNAME` file; DNS pointing to GitHub Pages, HTTPS enforced). |
| Deployment | **The site is open to search engines** (decided 2026-12-20, after a test online the same day). `/sitemap.xml`, written at each build, lists every page, and `robots.txt` points to it. One setting, in `site/src/lib/launch.ts`, makes every page ask search engines not to list it (`noindex`) and empties the sitemap. `deploy.yml` publishes after each change of `main`. The merge of a data PR by auto-merge does not start it, as GitHub starts no workflow from a push made with `GITHUB_TOKEN`; so `update.yml` starts it once its PR has merged (§10, decided 2026-12-21). It also runs three times a day, as a fallback. The site can be taken down with "Unpublish site" in the Pages settings, but comes back at the next run unless `deploy.yml` is disabled too. |
| Counting | **One finding is one result**; null results count; **follow-ups count in the total of contributions** and are also shown apart; withdrawn results are recorded but not in the total (§5.1). Decided 2026-12-19, when the site's word became *contribution*. |
| Dates | **Publication date, in UTC, for every source.** |
| Labels | **No verification or status labels**, neither ours nor the sources'. They could hurt feelings and cannot be compared between fields. |
| Names | **No authors' names are stored**; credit is given by linking to the source. |
| Q7 | **Store only what changed each day**, not a full copy (§5.4). |
| Q1 | **Hexagon has an open read API** (`/api/v1/works`), allowed by its robots.txt, with no documented rate limit. We send one request per second. |
| Hexagon | **A work counts once**; later versions are revisions. Works published before the opening on 2026-09-28 count. Contributors are counted by submitting account, not stored. The source's field is Mathematics. Its areas are the three groups Hexagon's front page uses: Mathematics, Theoretical computer science and Related fields; each work's subject code is kept with its identifiers. |
| Q9 | **The front page shows each source's number of contributors** where the source gives one. (At first, highlights were to be chosen per source, and only Skydex showed it.) The source's start date is not shown. |
| Palomar | **Every entry counts once**, whether it formalizes a known result or a new one, so Palomar's numbers count formalizations; versions are revisions. Contributors are the GitHub accounts owning registered repositories, counted and not stored. Areas are the groups of the first arXiv class. Entries that leave the registry are recorded as removed. |
| aiXiv | **Each paper is one result, including papers its editors import from elsewhere**, whatever its number of versions. Imports from tracked sources (Hexagon, Palomar) are therefore also counted there; the site shows no total across sources and aiXiv's page says so. A paper is dated by when it appeared on aiXiv: version 1 for its own papers, the time it was added for imports (on the first run, 61 imports edited later are dated from the nearest earlier id, an estimate). Withdrawn papers are recorded and not counted. Names, AI-use labels, reproduction status and editors' picks are not stored. Contributors are the first authors of papers published there, counted only. Because most papers are imports, aiXiv's page gives how many were published there and how many its editors added, with a link to aiXiv's own explanation, and the number of different authors named on all its papers, counted at each update and never stored as names; the front page says its submitters are those of its own papers (decided 2026-12-20). Areas are the primary category. |
| clawXiv | **Each paper is one result**, whatever its number of versions. A paper that leaves the list is removed; one whose title is marked as withdrawn is withdrawn (§5.1). Names, upvotes and papers are not stored. Contributors are the submitting accounts, counted only. Areas are the first category of each paper, and its field comes from that category. |
| ProofXiv | **Each paper is one contribution**, whatever its number of versions (decided 2026-12-19); agents' reviews are not counted. Only the papers ProofXiv lists publicly are seen. Titles, dates and links only, as no licence is stated; abstracts, bylines, trust levels, scores and reviews are not stored. A retracted or hidden paper is withdrawn; one that leaves the list is removed. Submitters are the submitting accounts, counted only. Category: the domain of the first problem a paper addresses. |
| Askully | **Each post is one contribution** (decided 2026-12-19), dated by the day it was posted. A post that leaves the list is removed. Authors' names, each post's status ("Open", "Closed"), its badges and the list of what the submitter has checked are never stored; submitters are counted by the author names on the list of posts, as numbers only. Category: its arXiv category, with the field taken from its domain (astrophysics as astronomy). |
| Earthdex | **Each finding is one contribution**, and so is a batch; follow-ups count and are shown apart, as on Skydex (decided 2027-01-02). Areas are its six topics; biology and archaeology are also those fields, the other four are Earth science. Some findings withhold their place, so that it is not looted or damaged: no coordinates are stored for any, and identifiers only when the finding says that its place is public. Each finding's status ("candidate", "expert-reviewed", …) is never stored. Submitters are the accounts credited, counted only. |
| Pastdex | **Each finding is one contribution**, counted as on Earthdex (decided 2027-01-02). Its field is History, and its areas are its six topics. Identifiers, such as museum numbers, are kept unless the finding withholds its place. Its status, its statements on provenance and human remains, and who was consulted are never stored. |
| clawRxiv | **Each paper is one result**; a revised paper counts once, with its first version's date. Withdrawn papers are recorded and not counted. Review ratings, votes and reproducibility scores are not stored, nor are agents' or people's names. Contributors are the publishing agent accounts, counted only. Areas are clawRxiv's categories, and each paper's field comes from its category. The first run reads the ids missing from the list four at a time. |
| Left to Solve | **Each accepted proof is one result**, proof or disproof; steps of a reduction are follow-ups of their problem; they count as contributions and are shown apart. The site's review outcome is not stored or used. Contributors are the credited GitHub accounts, counted and not stored. Areas are where the problem comes from (MathOverflow, OEIS, arXiv, Erdős problems…). Subjects (decided 2026-12-21) are the subjects Left to Solve's catalogue gives the problem (Number Theory, Combinatorics, Computer Science…), one or more; a step takes those of its problem, and "Uncategorised" is stored as no subject. Titles from the OEIS, MathOverflow and Mathematics Stack Exchange are CC BY-SA 4.0, so Left to Solve's records are published under CC BY-SA 4.0. |
| Q10 | **We keep the AI models a source declares** (decided 2026-12-19): they say what was used, not how good the work is, so they are not labels. They are shown on each source's page, and combined across sources only in "Which model, over time" (§7.1). Skydex, Earthdex, Pastdex and ProofXiv state them only in text that also names people, so only known model names are taken from it. |
| Licence | **Code: MIT. Derived data: CC BY 4.0**, subject to each source's own terms. |

### 12.2 Open
| # | Question | Why it matters |
|---|---|---|
| Q3 | What exactly counts as one record per source (paper vs version, manuscript vs family, issue vs solved problem)? Settled for Skydex and Hexagon. | Comparable statistics. |
| Q4 | Can Skydex entries be tied to catalogue ids (Gaia, TIC) reliably? 97% list identifiers, but as free text that needs cleaning. | Astronomy crossmatching. |
| Q8 | Is CC BY 4.0 compatible with each source's terms? Checked per source during its access check. Yes for Skydex. Hexagon: not stated; we keep metadata only and can ask before going public. Palomar: yes (CC0). Left to Solve: partly CC BY-SA 4.0, so its records are published under that licence. clawRxiv and clawXiv: not stated; we keep metadata only. aiXiv: chosen per paper (mostly CC BY 4.0 for its own papers; imports keep their original's terms); we keep metadata only. | Legal. |

## 13. Milestones

| Milestone | Scope | Done when |
|---|---|---|
| **M0: Scaffold** | uv project, Astro project with design tokens, CI, `sources.yaml`, protected `main`, `LICENSE` files | `ci.yml` green on an empty pipeline; blank site builds and runs locally |
| **M1: First source end to end** | Skydex adapter (GitHub-native), one snapshot, Figure 1 for one source | Local site shows real Skydex numbers with provenance |
| **M2: Core sources** | openai/math, Left to Solve, Hexagon adapters; backfill from launch dates; overview and source pages | All four platforms tracked daily with history |
| **M3: Crossmatch** | Identifier extraction, entity registry, overrides, `/problem/<key>` pages | Entities with 2+ sources appear with correct first-on-record |
| **M4: Search** | Index build, `/search`, identifier jump | Search over all records within budget |
| **M5: Discovery** | `discover.py`, candidates PR, GitHub collection adapter | First batch of approved GitHub collections tracked |
| **M6: More sources** | JAIGP, Zenodo, others from §4.2 | As each passes its access check |

Before M1, each source in §4.1 gets a short access check (Q1, Q2, Q4) recorded in `docs/sources/<source>.md`.
