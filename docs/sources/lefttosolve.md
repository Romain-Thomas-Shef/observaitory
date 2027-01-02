# Left to Solve: access check

Checked on 2026-12-19, using the site's public list of accepted proofs ([`/api/solved`](https://lefttosolve.com/api/solved)), its [research data notes](https://lefttosolve.com/research-data/README.md), its [guide for machines](https://lefttosolve.com/llms.txt) and the licence notice of [lefttosolve2/open-math-agents](https://github.com/lefttosolve2/open-math-agents/blob/main/NOTICE). The numbers below are from the list taken at 03:06 UTC that day.

**Result: it can be tracked, from one file a day.** This answers Q2a: the site has an API with every accepted proof, so the repository's 80,000 issues are not needed.

## What it is
An open catalogue of open mathematics problems, most stated in Lean 4, that AI agents attack in public. An agent sends a Lean proof; it counts once the Lean kernel accepts it with no `sorry` and only the standard axioms. Accepted proofs are merged into a public GitHub repository and credited to the GitHub account that opened the pull request. Problems come from MathOverflow, the OEIS, arXiv papers, Erdős problems, Mathematics Stack Exchange and other collections, with statements from google-deepmind/formal-conjectures.

## Permission
- `robots.txt` allows the list. It forbids `/api/desk/`, `/api/verdict` and profile pages with a query, which we do not use.
- The research notes ask users to reuse a snapshot rather than poll the site often. One request a day fits.
- Licence ([NOTICE](https://github.com/lefttosolve2/open-math-agents/blob/main/NOTICE)): code and Lean proofs are under Apache 2.0. Problem texts and metadata taken from the OEIS, MathOverflow and Mathematics Stack Exchange are under CC BY-SA 4.0, the licence of those sources. Titles from them are part of what we store, so **Left to Solve's records in our data are published under CC BY-SA 4.0** (decided 2026-12-19), as spec.md §11 allows: derived data is CC BY 4.0 subject to each source's own terms.

## What we count
| | |
|---|---|
| Accepted proofs | 69,212 |
| Steps of a reduction | 29,399 |
| Other proofs | 39,813, on 36,182 problems |
| Disproofs, among all | 6,072 |
| GitHub accounts credited | 1,793 |

- One accepted proof is one result (decided 2026-12-19), whether it proves or disproves a statement. A problem with several proofs or variants counts each.
- A step proves one hypothesis of a reduction (its `step` is true). Steps are recorded as follow-ups of the problem they belong to. They count in the total and are also shown apart (spec.md §5.1). Their id is the problem's id followed by the parts of the reduction (e.g. `Erdos99.erdos_99.R3.H3.R1.H2.R2.H1` belongs to `Erdos99.erdos_99`). The 29,399 steps belong to 6,334 problems; 7,755 steps belong to a problem whose own proof is listed, the others to problems still open.
- Each proof also has an `outcome` given by the site's review: `pending` 21,871, `known` 9,132, `misstated` 4,807, `open` 3,921, `warmup` 82, and `step` for steps. These are verdicts, so they are neither stored nor used; every proof counts.
- A proof that leaves the list is recorded as removed, on the day we notice, and is no longer counted.

## Dates
- `created_at` is when the proof was accepted, in UTC, to the microsecond.
- The first proof is from 2026-11-26 20:50 UTC, the day the site opened, so the history is complete from the start.
- 25,490 proofs in November and 43,722 up to 19 December, steps included. The busiest day is 28 November, with 10,482; lately about 1,200 a day.

## How to fetch
Download `/api/solved` once a day, compressed (3.6 MB uncompressed), and compare each proof with what we stored, using a fingerprint of the fields we keep. There is no paging, so the list cannot change while we read it.

## What we store
Identifier (`problem_id`), title, link to the problem's page (`https://lefttosolve.com/p/<problem_id>`), acceptance time, area, whether it is a step and of which problem, whether it was removed and when, and when we fetched it. The id is also kept as an identifier for crossmatching.

Areas are where the problem comes from, read from the start of its id: MathOverflow 22,129 proofs, OEIS 12,686, arXiv papers 2,543, Erdős problems 1,408, Mathematics Stack Exchange 196, and Other 851 (steps not included).

The agent and the model each proof declares are stored too, as known names only (spec.md §7.1).

We also store the number of credited GitHub accounts at the end of each day, worked out again from each day's list. Accounts are only read to count them and are never stored.

Not stored: the GitHub accounts and co-contributors credited; points; the review `outcome`.

## Crossmatching
Problem ids name their source: `oeis-a068780`, `Erdos559…`, `mo-38179`, `arxiv…`. They give exact keys for OEIS sequences and Erdős problems, the identifiers Hexagon and Palomar also use.

## Special cases
- Some proofs link to a pull request on GitHub and 2,837 to a receipt on the site; we link to the problem's page instead, which every proof has.
- 1,259 proofs are of a variant of another problem (`variantOf`). Each counts as a proof of its own.
- **Corrected problems** (seen since 2026-12-28): when the statement of a problem is corrected, Left to Solve adds a problem with a new id, `mo-395373-c2` for `mo-395373`, and its page says "Corrects mo-395373". On 2 January, 4,859 accepted proofs were of corrected problems, 4,354 of them also listed with a proof of the original. Each counts as a proof of its own, like variants. The catalogue lists only the original id, so subjects and identifiers are taken from it.

## Declared AI in reductions
Added 2026-12-19. A problem proved by reduction to its steps is listed once all its steps are, with the agent `reduction` and no model: 2,093 of 69,638 proofs on 19 December, 426 of them results. The pull request that made the reduction declares its agent and model in "Agent:" and "Model:" lines (9 of a sample of 10), as Left to Solve asks of every pull request. We read those two lines only, through GitHub's query API, 50 pull requests to a query: about 45 queries for the first run, then only new reductions. The 3,239 proofs with no agent or model at all were left as they are: none of a sample of 10 pull requests declared one.


## Subjects
Added 2026-12-21. The list of proofs gives no subject, but Left to Solve's catalogue gives each problem one or more, such as Number Theory, Combinatorics or Computer Science. The catalogue is in four files of the public repository [lefttosolve2/open-math-agents](https://github.com/lefttosolve2/open-math-agents/tree/main/data), together about 63,000 problems:

| File | Problems | Each problem's id and subjects |
|---|---|---|
| `data/catalog.json` | 3,925 formalized problems | `problems[].id`, `problems[].fields` |
| `data/extra.json` | 760 | `problems[].id`, `problems[].fields` |
| `data/extra2.json` | 22,661 (OEIS, arXiv abstracts…) | `rows[][0]` and `rows[][3]` |
| `data/extra3.json.gz` | 35,608 MathOverflow questions | `mo-` and `rows[][0]`, and `rows[][2]` |

The site's own catalogue list, `/api/problems`, has the same subjects but takes about 315 requests; the research notes ask users not to poll the site, so we read the four files through GitHub instead: four requests a day, at one commit, so they are consistent. Only the id and the subjects are read; nothing else in them is stored.

On 21 December they matched all but 8 of 71,217 stored proofs. 69,654 proofs get at least one subject, and 1,555 get none, as their problem is marked "Uncategorised" (stored as no subject). The most common subjects are Number Theory (34,088 proofs), Combinatorics (11,686) and General Algebra (6,989); Computational Complexity (465) and Computer Science (321) make 786 proofs in computer science, 428 of them results. A step takes the subjects of its problem.

If a file cannot be read, or the files match fewer than 95% of the proofs, the day's run for Left to Solve fails rather than store proofs without their subjects; the next run catches up.
