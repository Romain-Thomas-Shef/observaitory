import assert from "node:assert/strict";
import { readdirSync, readFileSync } from "node:fs";
import { test } from "node:test";
import { atomFeed, cardTitle, excerpt, figuresOf, firstSentence, largestOn, noteParts, readNote, sortNotes, stamp, TO_WRITE, upToNote } from "./controlroom.ts";

const file = "/x/site/src/control-room/2026-12-22-looking-at-oddsky.md";

test("a note takes its address from its file name and its time in UTC", () => {
  const note = readNote(file, { title: " Looking at Oddsky ", date: new Date("2026-12-22T21:40:00Z") }, "<p>Hi.</p>");
  assert.deepEqual(note, {
    id: "2026-12-22-looking-at-oddsky",
    title: "Looking at Oddsky",
    date: "2026-12-22T21:40:00.000Z",
    html: "<p>Hi.</p>",
  });
  assert.equal(readNote(file, { title: "T", date: "2026-12-22T23:00:00+01:00" }, "").date, "2026-12-22T22:00:00.000Z");
});

test("a note can name its author", () => {
  assert.equal(readNote(file, { title: "T", date: "2026-12-22", author: " A. Writer " }, "").author, "A. Writer");
  assert.throws(() => readNote(file, { title: "T", date: "2026-12-22", author: "" }, ""), /author/);
  assert.throws(() => readNote(file, { title: "T", date: "2026-12-22", author: 3 }, ""), /author/);
});

test("a note with a wrong name, no title or a date of another day stops the build", () => {
  assert.throws(() => readNote("/x/Looking.md", { title: "T", date: "2026-12-22" }, ""), /file name/);
  assert.throws(() => readNote(file, { date: "2026-12-22" }, ""), /title/);
  assert.throws(() => readNote(file, { title: "T" }, ""), /date/);
  assert.throws(() => readNote(file, { title: "T", date: "2026-12-21T10:00:00Z" }, ""), /not the day/);
});

test("notes run newest first", () => {
  const n = (id: string, date: string) => ({ id, title: id, date, html: "" });
  const sorted = sortNotes([n("a", "2026-12-19T09:00:00.000Z"), n("c", "2026-12-22T09:00:00.000Z"), n("b", "2026-12-22T09:00:00.000Z")]);
  assert.deepEqual(sorted.map((x) => x.id), ["b", "c", "a"]);
});

test("the date stamp is in UTC", () => {
  assert.deepEqual(stamp("2026-12-22T21:40:00.000Z"), { day: "22 Dec 2026", time: "21:40 UTC" });
  assert.deepEqual(stamp("2026-09-03T07:05:00.000Z"), { day: "3 Sep 2026", time: "07:05 UTC" });
});

test("the description is the note's first sentence, without markup", () => {
  assert.equal(firstSentence("<p>Checked <a href='/x'>Oddsky</a> today. It is open.</p>"), "Checked Oddsky today.");
  assert.equal(firstSentence("<p>On <a href='/x'>Skydex</a>, and <em>here</em>, <br>today.</p>"), "On Skydex, and here, today.");
  assert.equal(firstSentence("<p>No full stop</p>"), "No full stop");
  assert.ok(firstSentence(`<p>${"word ".repeat(80)}</p>`).length <= 200);
});

test("the feed gives every note, newest first, with its text escaped", () => {
  const notes = [
    { id: "2026-12-19-first", title: "First", date: "2026-12-19T09:30:00.000Z", html: "<p>One</p>" },
    { id: "2026-12-22-a-b", title: "A & B", date: "2026-12-22T21:40:00.000Z", html: "<p>Two</p>", author: "A. Writer" },
  ];
  const feed = atomFeed(notes, new URL("https://example.org"));
  assert.ok(feed.startsWith('<?xml version="1.0" encoding="utf-8"?>\n<feed xmlns="http://www.w3.org/2005/Atom" xml:base="https://example.org/">'));
  assert.match(feed, /<updated>2026-12-22T21:40:00.000Z<\/updated>/);
  assert.deepEqual([...feed.matchAll(/<id>(.*?)<\/id>/g)].map((m) => m[1]), [
    "https://example.org/control-room/",
    "https://example.org/control-room/2026-12-22-a-b/",
    "https://example.org/control-room/2026-12-19-first/",
  ]);
  assert.match(feed, /<title>A &amp; B<\/title>/);
  assert.match(feed, /<content type="html">&lt;p&gt;Two&lt;\/p&gt;<\/content>/);
  assert.equal([...feed.matchAll(/<author><name>A\. Writer<\/name><\/author>/g)].length, 1);
});

test("a short title on a card is large, on one line", () => {
  assert.deepEqual(cardTitle("Looking at Oddsky"), { size: 76, lines: ["Looking at Oddsky"] });
});

test("a longer title wraps, and gets smaller before it is cut", () => {
  const long = "A note whose title is long enough that it needs two or three lines on the card";
  const { size, lines } = cardTitle(long);
  assert.equal(size, 76);
  assert.ok(lines.length > 1 && lines.length <= 3);
  assert.equal(lines.join(" "), long);
  for (const line of lines) assert.ok(line.length <= Math.floor(1072 / 38));

  const longer = "word ".repeat(40).trim();
  const cut = cardTitle(longer);
  assert.equal(cut.size, 54);
  assert.equal(cut.lines.length, 3);
  assert.ok(cut.lines[2].endsWith("…"));
  for (const line of cut.lines) assert.ok(line.length <= Math.floor(1072 / 27));
});

test("the list shows a note's first paragraph", () => {
  assert.equal(excerpt("<p>One <a href='/x'>link</a>.</p>\n<p>Two.</p>"), "<p>One <a href='/x'>link</a>.</p>");
  assert.equal(excerpt("<ul>\n<li>a</li>\n</ul>\n<p>b</p>"), "<ul>\n<li>a</li>\n</ul>");
  assert.equal(excerpt("<p>Only one.</p>"), "<p>Only one.</p>");
});

test("a note asks for figures by a line of its own", () => {
  const html = "<p>One.</p>\n<p>::: figure unique-contributions</p>\n<p>Two.</p>";
  assert.deepEqual(figuresOf(html), ["unique-contributions"]);
  assert.deepEqual(noteParts(html), [{ html: "<p>One.</p>\n" }, { figure: "unique-contributions" }, { html: "\n<p>Two.</p>" }]);
  assert.throws(() => readNote("/x/2026-12-22-a.md", { title: "A", date: "2026-12-22T10:00:00Z" }, "<p>::: figure nope</p>"), /no figure called "nope"/);
  // The list, the description and the feed leave it out.
  assert.equal(excerpt("<p>::: figure unique-contributions</p>\n<p>Two.</p>"), "<p>Two.</p>");
  assert.equal(firstSentence(html), "One.");
  const note = readNote("/x/2026-12-22-a.md", { title: "A", date: "2026-12-22T10:00:00Z" }, html);
  const feed = atomFeed([note], new URL("https://observaitory.org"));
  assert.ok(!feed.includes(":::"));
  assert.match(feed, /The figure is on the note/);
});

test("a note's figure stops at the note's day", () => {
  const dates = ["2026-12-20", "2026-12-21", "2026-12-22", "2026-12-23"];
  assert.deepEqual(upToNote(dates, [1, 2, 3, 4], "2026-12-22T12:01:00.000Z"), { dates: dates.slice(0, 3), values: [1, 2, 3] });
  assert.deepEqual(upToNote(dates.slice(0, 2), [1, 2], "2026-12-22T12:01:00.000Z").values, [1, 2]);
});

test("a figure can stop at an earlier day than the note's", () => {
  const html = "<p>::: figure unique-contributions until 2026-12-20</p>";
  assert.deepEqual(noteParts(html), [{ figure: "unique-contributions", until: "2026-12-20" }]);
  assert.deepEqual(figuresOf(html), ["unique-contributions"]);
  assert.equal(firstSentence(`${html}<p>One.</p>`), "One.");
});

test("no note is left unfinished", () => {
  const folder = new URL("../control-room/", import.meta.url);
  for (const name of readdirSync(folder).filter((n) => n.endsWith(".md")))
    assert.ok(!readFileSync(new URL(name, folder), "utf-8").includes(TO_WRITE), `${name} still has a "${TO_WRITE}" line`);
});

test("the largest platforms are those of the figure's day, with their change over 7 days", () => {
  const dates = Array.from({ length: 10 }, (_, i) => `2026-12-${11 + i}`);
  const sources = [
    { name: "steady", cumulative: [10, 11, 12, 13, 14, 15, 16, 17, 18, 19] },
    { name: "late", cumulative: [0, 0, 0, 0, 0, 0, 0, 0, 5, 900] },
    { name: "big", cumulative: Array(10).fill(50) },
    { name: "empty", cumulative: Array(10).fill(0) },
  ];
  const on = (day: string, n = 5) => {
    const { last, platforms } = largestOn(dates, sources, day, n);
    return [last, ...platforms.map((p) => `${p.source.name} ${p.total} ${p.change}`)];
  };
  assert.deepEqual(on("2026-12-19"), ["2026-12-19", "big 50 0", "steady 18 7", "late 5 5"]);
  assert.deepEqual(on("2026-12-19", 1), ["2026-12-19", "big 50 0"]);
  // A note written after the last day of data, and one from before 7 days of data.
  assert.deepEqual(on("2026-12-25T09:00:00Z"), ["2026-12-20", "late 900 900", "big 50 0", "steady 19 7"]);
  assert.deepEqual(on("2026-12-12"), ["2026-12-12", "big 50 50", "steady 11 11"]);
});
