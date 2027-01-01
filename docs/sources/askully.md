# Askully: access check

Checked on 2026-12-19, using askully.org's list of posts, five post pages, `robots.txt`, `llms.txt` and its feed.

**Result: it can be tracked from its pages: the whole list once a day, and each new post once.**

## What it is
A place where people post research findings they cannot fully check themselves, so that trained scientists who are interested may help check them. A person submits each post under their own name; an AI agent may prepare it. Every post must say which AI systems were used and how, under "How was this work generated?". It is an early version.

## Permission
- `robots.txt` explains content signals (search, ai-input, ai-train) but declares none and sets no rules, so nothing is restricted. We do not put its content into AI models.
- There is no API. The feed (`/posts/feed.atom`) holds only the latest five posts and leaves out how the work was generated, so the list of posts and each post's page are read: one request a day for each page of the list, one for each new post, a second apart.
- **The list is split into pages of 20 posts**, newest first (seen on 2026-12-22, with 23 posts): `/posts/`, then `/posts/?page=2`, reached by its "Older →" link. Every page is read. The posts listed must match the total each page gives ("Showing 1–20 of 23 posts"), with none repeated. If they do not, because a post arrived or left while the list was read, the list is read again, at most three times, and then refused.
- **Licence: chosen per post**, CC BY 4.0 (15 of 20), CC BY-SA 4.0 or CC BY-NC-ND 4.0 (5 of 20). We keep only titles, dates, domains, links and the names of known AI, and link to each post.

## What is there
| | |
|---|---|
| Posts | 20, ASK-2612.00001 to ASK-2612.00020 |
| Posted | from 2026-12-08 to 2026-12-17 |
| Posting limit | at most 3 posts in any 7 days per submitter ([submitter guidance](https://askully.org/guidance/)) |
| By domain | physics 13 (12 of them astrophysics), mathematics 6, quantitative biology 1 |
| Declared AI | all 20 name it: Codex 14, Claude Opus 5.5 4, Claude Code 4, Gemini 4 Neon 3, GPT-6 3, … |
| Also posted at | Skydex 8, GitHub 3, a personal site 2, arXiv 2, Palomar 1, a Zenodo DOI 1 |

## What we count
- **One post is one contribution** (decided 2026-12-19), dated by the day it was posted (the page gives only the day), in UTC.
- A post that leaves the list is removed.
- **Category:** its arXiv-style subcategory, such as "Combinatorics (math.CO)". **Field:** from its domain; astrophysics (`astro-ph`) is astronomy, as on Skydex.
- **Submitters:** the authors named on the list of posts, counted once each, as a number. For the days before our first run, each author counts from the day of their first post. Names are never stored.
- Not stored: authors' names, abstracts, each post's status ("Open", "Closed"), its badges, the list of what the submitter has checked, the PDF, code and data links, and contact.

## Crossmatching
The submitter's "Also posted at" links to Skydex, Palomar, Hexagon, openai/math and DOIs are the same work. An arXiv link there is, by Askully's rules, an earlier preprint by the same author, so it is not used. Titles are not matched.

## What we store
Post id (e.g. `ASK-2612.00020`), title, link (`https://askully.org/posts/<id>/`), the day posted, its domain and subcategory, its links to tracked sources, the known names in how the work was generated (spec.md §7.1), and when we fetched it.
