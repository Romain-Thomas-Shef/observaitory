The Control Room's notes (spec.md §8.5).

One Markdown file per note, named <YYYY-MM-DD>-<slug>.md in lower case,
for example 2026-12-22-looking-at-oddsky.md. The file name gives the
note's address: /control-room/2026-12-22-looking-at-oddsky/.

Each file starts with its title and its time in UTC, on the day of its name:

---
title: Looking at Oddsky
date: 2026-12-22T21:40:00Z
---

An author can be added on a third line, such as "author: A. Writer"; it is
shown under the date and in the feed. Without it, no name is shown.

Then the text, in Markdown. Keep it short. Numbers link to the page
they come from. A note is not rewritten after its day, except to fix
a mistake, which the note then says.

A note proposed with the issue form "Propose a note for the Control Room"
(label "note") becomes a file like this once it is checked: its title, the
day and time it is published, its author, then its text. The author is the
GitHub handle of who opened the issue (@handle), unless the issue gives
another name, or ticks "Publish this note without a name": then no author.
Write a handle in quotes, as YAML needs: author: "@handle".

Or, once a note issue is checked, add the label "publish note" to it: the
workflow note.yml then writes the file and opens a pull request with it,
showing the note's preview image at the top.

The weekly update starts from a draft: "uv run python -m pipeline.weekly"
writes it here with last week's numbers. Replace each line that starts with
TO WRITE, or remove it with its heading; the tests fail while one is left.
If it is published on a later day, change the day in its name and its date.
