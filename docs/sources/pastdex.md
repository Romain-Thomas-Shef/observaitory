# Pastdex: access check

Checked on 2027-01-02, using commit `c4224db` of [dexes-org/pastdex](https://github.com/dexes-org/pastdex) and the public pages of [pastdex.org](https://pastdex.org). The numbers below are from that day.

**Result: it can be tracked.** It was split from [Earthdex](earthdex.md) in December 2026 and has the same format, so the same code reads it. This page gives only what differs.

## What it is
An open index of findings about the human past: readings of ancient scripts, joins between broken tablets, lost texts, word origins, corrected records. Submissions are pull requests, pass automated checks and are then published; nobody reviews them first.

## Permission
Findings are under CC BY 4.0 and code under MIT. `robots.txt` allows access, except to `/pr/`. We do not read the website.

## What we count
| | |
|---|---|
| Findings | 100 |
| Follow-ups | 2 |
| Marked as withdrawn | 0 |
| Batches, each counting once | 9 |
| Accounts credited | 13, the same as on the site's page of contributors |

- Most findings (69) are credited to one account, so the platform's numbers mostly follow one person's activity.
- One finding credits its author by a handle with an underscore, which GitHub accounts cannot have. We do not count such handles; the same person is counted from their other findings.

## Dates
From `findings/_timestamps.json`, in UTC. The first finding is from 2026-12-29; 97 of the 100 came out on 29 and 30 December.

## Entries shared with Earthdex
None: entries that moved at the split are on one of the two only.

## Places and identifiers
Every finding says `location: none`, as it is not about a place or its object is in a known collection. We store no coordinates. Identifiers (museum numbers, shelfmarks, catalogues) are kept when the place is `none` or `public`, and left out when it is `withheld`.

**Also not stored:** the status, who vouched for a finding, and what it says about provenance, human remains and the communities consulted.

## Areas and field
Each finding chooses one of six topics, which are its area: Language (28), Ideas (22), Craft (17), Lives (15), Power (13), Trade (5). The field is History for all. Follow-ups have no topic.

## Crossmatching and declared AI
As for Earthdex. DOIs name the texts and datasets used, so they give no matching key.
