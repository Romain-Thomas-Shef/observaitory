import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { parse } from "yaml";
import { readNote } from "./controlroom.ts";
import { FIELDS, noteFromIssue, readForm, slug } from "./noteissue.ts";

const now = new Date("2026-12-22T11:44:48.123Z");

/** An issue body as GitHub writes it for the form. */
const body = (answers: Partial<Record<keyof typeof FIELDS, string>>) =>
  [
    `### ${FIELDS.title}\n\n${answers.title ?? "_No response_"}`,
    `### ${FIELDS.text}\n\n${answers.text ?? "_No response_"}`,
    `### ${FIELDS.sources}\n\n${answers.sources ?? "_No response_"}`,
    `### ${FIELDS.author}\n\n${answers.author ?? "_No response_"}`,
    `### ${FIELDS.signature}\n\n${answers.signature ?? "- [ ] Publish this note without a name"}`,
  ].join("\n\n");

/** Reads a note file back as the site does, so what the workflow writes is what the build accepts. */
function roundTrip(file: string, content: string) {
  const [, header, text] = content.match(/^---\n([\s\S]*?)\n---\n\n([\s\S]*)$/)!;
  return { note: readNote(`/x/${file}`, parse(header), text), text };
}

test("the form's questions match the issue form", () => {
  const form = readFileSync(new URL("../../../.github/ISSUE_TEMPLATE/4-note.yml", import.meta.url), "utf8");
  for (const label of Object.values(FIELDS)) assert.ok(form.includes(`label: ${label}`), label);
});

test("the issue's answers are read, and empty ones left out", () => {
  const form = readForm(body({ title: "A title", text: "Line one.\r\n\r\n### Not a question, as it is inside\n\nmore" }));
  assert.equal(form.get(FIELDS.title), "A title");
  assert.equal(form.get(FIELDS.text), "Line one.\n\n### Not a question, as it is inside\n\nmore");
  assert.equal(form.has(FIELDS.author), false);
});

test("a note is signed with the opener's handle by default", () => {
  const r = noteFromIssue({ number: 7, login: "someone", body: body({ title: "Looking at Oddsky", text: "Some text.\n\nMore." }) }, now);
  assert.ok("note" in r);
  assert.equal(r.note.file, "2026-12-22-looking-at-oddsky.md");
  const { note, text } = roundTrip(r.note.file, r.note.content);
  assert.equal(note.title, "Looking at Oddsky");
  assert.equal(note.date, "2026-12-22T11:44:48.000Z");
  assert.equal(note.author, "@someone");
  assert.equal(text, "Some text.\n\nMore.\n");
});

test("another name, or none, when the issue asks", () => {
  const named = noteFromIssue({ number: 7, login: "someone", body: body({ title: "T", text: "x", author: "A. Writer" }) }, now);
  assert.ok("note" in named && named.note.author === "A. Writer");
  const none = noteFromIssue(
    { number: 7, login: "someone", body: body({ title: "T", text: "x", author: "A. Writer", signature: "- [X] Publish this note without a name" }) },
    now,
  );
  assert.ok("note" in none);
  assert.equal(none.note.author, undefined);
  assert.equal(roundTrip(none.note.file, none.note.content).note.author, undefined);
});

test("titles with quotes and colons survive the header", () => {
  const title = 'First light: "100,000" contributions';
  const r = noteFromIssue({ number: 7, login: "a", body: body({ title, text: "x" }) }, now);
  assert.ok("note" in r);
  assert.equal(roundTrip(r.note.file, r.note.content).note.title, title);
});

test("the address is short, plain and never empty", () => {
  assert.equal(slug("Erdős, again: what's new?", "note-1"), "erdos-again-what-s-new");
  assert.ok(slug("word ".repeat(40), "note-1").length <= 60);
  assert.equal(slug("¿¡!?", "note-9"), "note-9");
});

test("an issue without a title or text, or with HTML or odd links, gets reasons and no note", () => {
  const empty = noteFromIssue({ number: 7, login: "a", body: "Hello" }, now);
  assert.ok("errors" in empty && empty.errors.length === 2);
  const html = noteFromIssue({ number: 7, login: "a", body: body({ title: "T", text: "Hi <script>x</script>" }) }, now);
  assert.ok("errors" in html && /HTML/.test(html.errors[0]));
  const link = noteFromIssue({ number: 7, login: "a", body: body({ title: "T", text: "[x](javascript:alert(1))" }) }, now);
  assert.ok("errors" in link && /must start/.test(link.errors[0]));
  const ok = noteFromIssue({ number: 7, login: "a", body: body({ title: "T", text: "`<b>` and [a](/platforms/) and [b](https://x.org)" }) }, now);
  assert.ok("note" in ok);
});
