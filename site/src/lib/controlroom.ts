/** The Control Room: notes and conversations written by people (spec.md §8.5). Pure functions, so they can be tested. */

export interface Note {
  /** `<YYYY-MM-DD>-<slug>`, from the file name; the note's address is `/control-room/<id>/`. */
  id: string;
  title: string;
  /** ISO time in UTC. */
  date: string;
  /** The note's text, as HTML. */
  html: string;
  /** Who wrote it, when the note says so. */
  author?: string;
}

const NAME = /^(\d{4}-\d{2}-\d{2})-[a-z0-9]+(?:-[a-z0-9]+)*$/;

/** Checks one note file and turns it into a note; a mistake stops the build, saying which file. */
export function readNote(path: string, frontmatter: Record<string, unknown>, html: string): Note {
  const id = path.split("/").at(-1)!.replace(/\.md$/, "");
  const fail = (why: string): never => {
    throw new Error(`Control Room note ${path}: ${why}`);
  };
  const day = id.match(NAME)?.[1] ?? fail("its file name must be <YYYY-MM-DD>-<slug>.md, in lower case");
  const title = typeof frontmatter.title === "string" ? frontmatter.title.trim() : "";
  if (!title) fail("it needs a title");
  const raw = frontmatter.date instanceof Date ? frontmatter.date.toISOString() : String(frontmatter.date ?? "");
  const time = new Date(raw);
  if (!raw || Number.isNaN(time.getTime())) fail("it needs a date, such as 2026-12-22T21:40:00Z");
  const date = time.toISOString();
  if (date.slice(0, 10) !== day) fail(`its date (${date.slice(0, 10)}, UTC) is not the day in its file name (${day})`);
  try {
    figuresOf(html, id);
  } catch (e) {
    fail((e as Error).message.replace(`${id}: `, ""));
  }
  if (frontmatter.author === undefined) return { id, title, date, html };
  const author = typeof frontmatter.author === "string" ? frontmatter.author.trim() : "";
  if (!author) fail("its author, when given, must be a name");
  return { id, title, date, html, author };
}

/** Newest first; notes of the same time by address, so the order never changes between builds. */
export const sortNotes = (notes: Note[]): Note[] =>
  [...notes].sort((a, b) => b.date.localeCompare(a.date) || a.id.localeCompare(b.id));

/** "22 Dec 2026" and "21:40 UTC", for the date stamp. */
export function stamp(iso: string): { day: string; time: string } {
  const d = new Date(iso);
  const day = d.toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" });
  const time = d.toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit", hour12: false, timeZone: "UTC" });
  return { day: day.replace("Sept", "Sep"), time: `${time} UTC` };
}

/** The text without its markup, as one line. */
export const plain = (html: string): string =>
  withoutFigures(html)
    // A link or an emphasis is part of its line, so "<a>Skydex</a>, where" gets no space.
    .replace(/<\/?(?:a|abbr|b|code|del|em|i|s|span|strong|sub|sup)\b[^>]*>/gi, "")
    .replace(/<[^>]*>/g, " ")
    .replace(/&nbsp;/g, " ")
    .replace(/&amp;/g, "&")
    .replace(/&lt;/g, "<")
    .replace(/&gt;/g, ">")
    .replace(/&quot;/g, '"')
    .replace(/&#39;/g, "'")
    .replace(/\s+/g, " ")
    .trim();

/** The first sentence, for the link preview; at most about 200 characters. */
export function firstSentence(html: string): string {
  const text = plain(html);
  const sentence = text.match(/^.*?[.!?](?=\s|$)/)?.[0] ?? text;
  return sentence.length <= 200 ? sentence : `${sentence.slice(0, 197).replace(/\s+\S*$/, "")}…`;
}

const escape = (s: string) => s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");

/** The Atom feed of every note, with its full text; `xml:base` lets readers follow the notes' links to our pages. */
export function atomFeed(notes: Note[], site: URL): string {
  const home = new URL("/control-room/", site).href;
  const sorted = sortNotes(notes);
  const updated = sorted[0]?.date ?? "2026-12-22T00:00:00.000Z";
  const entries = sorted.map((n) => {
    const url = new URL(`/control-room/${n.id}/`, site).href;
    return `  <entry>
    <title>${escape(n.title)}</title>
    <link href="${url}"/>
    <id>${url}</id>
    <published>${n.date}</published>
    <updated>${n.date}</updated>
${n.author ? `    <author><name>${escape(n.author)}</name></author>
` : ""}    <content type="html">${escape(withoutFigures(n.html, `<p><a href="${url}">The figure is on the note's page.</a></p>`))}</content>
  </entry>
`;
  });
  return `<?xml version="1.0" encoding="utf-8"?>
<feed xmlns="http://www.w3.org/2005/Atom" xml:base="${new URL("/", site).href}">
  <title>The Control Room: The observAItory</title>
  <subtitle>Notes and conversations about AI-assisted research, written by people.</subtitle>
  <link href="${home}"/>
  <link rel="self" href="${new URL("/control-room/feed.xml", site).href}"/>
  <id>${home}</id>
  <updated>${updated}</updated>
  <author><name>The observAItory</name></author>
${entries.join("")}</feed>
`;
}

/** Words into lines of at most `width` characters; a word longer than a line gets one to itself. */
export function wrap(text: string, width: number): string[] {
  const lines: string[] = [];
  for (const word of text.split(/\s+/).filter(Boolean)) {
    const last = lines.at(-1);
    if (last !== undefined && last.length + 1 + word.length <= width) lines[lines.length - 1] = `${last} ${word}`;
    else lines.push(word);
  }
  return lines;
}

/**
 * A note's title on its preview card (spec.md §8.5): the largest size at which it fits on three
 * lines, else the smallest, cut with "…". Widths are estimated at half the font size a character,
 * a little wider than Quattrocento's average, so a line never runs past the card.
 */
export function cardTitle(title: string, room = 1072): { size: number; lines: string[] } {
  const sizes = [76, 64, 54];
  const width = (size: number) => Math.floor(room / (size * 0.5));
  for (const size of sizes) {
    const lines = wrap(title, width(size));
    if (lines.length <= 3 && lines.every((l) => l.length <= width(size))) return { size, lines };
  }
  const size = sizes.at(-1)!;
  const lines = wrap(title, width(size)).slice(0, 3);
  const last = lines[2].slice(0, width(size) - 1).replace(/\s+\S*$/, "");
  lines[2] = `${last || lines[2].slice(0, width(size) - 1)}…`;
  return { size, lines };
}

/**
 * The start of a note for the list page (spec.md §8.5): its first paragraph, which the page cuts
 * to a few lines. A note that starts with something else, such as a list, gives its first block.
 */
export function excerpt(html: string): string {
  const first = withoutFigures(html).trim().match(/^<(p|ul|ol|blockquote|h[1-6])\b[^>]*>[\s\S]*?<\/\1>/);
  return first ? first[0] : withoutFigures(html).trim();
}

/** The figures a note can ask for (spec.md §8.5), with a line of its own: `::: figure <name>`, or `::: figure <name> until <YYYY-MM-DD>`. */
export const FIGURES = ["unique-contributions", "largest-platforms"] as const;
export type FigureName = (typeof FIGURES)[number];
/** The marker as Markdown writes it: a paragraph of its own. */
const MARKER = /<p>:::\s*figure\s+([a-z0-9-]+)(?:\s+until\s+(\d{4}-\d{2}-\d{2}))?\s*<\/p>/g;

/** What the weekly draft leaves for its author (pipeline/weekly.py); a published note has none. */
export const TO_WRITE = "TO WRITE";

/** The figures a note asks for, in order. Unknown names stop the build, with the note's name. */
export function figuresOf(html: string, id = "note"): FigureName[] {
  return [...html.matchAll(MARKER)].map(([, name]) => {
    if (!(FIGURES as readonly string[]).includes(name))
      throw new Error(`${id}: no figure called "${name}"; known: ${FIGURES.join(", ")}`);
    return name as FigureName;
  });
}

/** A note's text cut at its figures: text, figure, text… */
export function noteParts(html: string): ({ html: string } | { figure: FigureName; until?: string })[] {
  const parts: ({ html: string } | { figure: FigureName; until?: string })[] = [];
  let at = 0;
  for (const m of html.matchAll(MARKER)) {
    if (m.index > at) parts.push({ html: html.slice(at, m.index) });
    parts.push({ figure: m[1] as FigureName, ...(m[2] ? { until: m[2] } : {}) });
    at = m.index + m[0].length;
  }
  if (at < html.length) parts.push({ html: html.slice(at) });
  return parts.filter((p) => !("html" in p) || p.html.trim());
}

/** The text without its figures, or with `instead` in their place (the feed's link). */
export const withoutFigures = (html: string, instead = ""): string => html.replace(MARKER, instead);

/**
 * A daily series up to the note's day, or the earlier one it asks for, so a figure keeps showing what the note was written about
 * (spec.md §8.5). Days are ISO dates, in order.
 */
export function upToNote(dates: string[], values: number[], noteDate: string): { dates: string[]; values: number[] } {
  const day = noteDate.slice(0, 10);
  const n = dates.findLastIndex((d) => d <= day) + 1;
  return { dates: dates.slice(0, n), values: values.slice(0, n) };
}

/**
 * The largest platforms at the end of `day`, or of the last day of data before it, with the change
 * over the 7 days up to it (spec.md §8.5). Ranked as they were that day, so a note keeps its own.
 */
export function largestOn<S extends { cumulative: number[] }>(
  dates: string[],
  sources: S[],
  day: string,
  n: number,
): { last: string; platforms: { source: S; total: number; change: number }[] } {
  const at = dates.findLastIndex((d) => d <= day.slice(0, 10));
  const platforms = sources
    .map((source) => {
      const total = source.cumulative[at] ?? 0;
      return { source, total, change: total - (source.cumulative[at - 7] ?? 0) };
    })
    .filter((p) => p.total > 0)
    .sort((a, b) => b.total - a.total)
    .slice(0, n);
  return { last: dates[at], platforms };
}
