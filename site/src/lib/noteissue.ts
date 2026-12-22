/**
 * Turns an issue made with the form "Propose a note for the Control Room" into a note file
 * (spec.md §8.5, §10). Pure functions, so they can be tested; `scripts/note-from-issue.ts` runs
 * them in `note.yml`. No dependency: the header is written with JSON strings, which YAML reads.
 */

/** The form's questions, as GitHub writes them in the issue (`.github/ISSUE_TEMPLATE/4-note.yml`). */
export const FIELDS = {
  title: "Title",
  text: "The note",
  sources: "Where its numbers come from",
  author: "Name to show under the date (optional)",
  signature: "Signature",
} as const;

/** What GitHub writes for a question left empty. */
const EMPTY = "_No response_";

/**
 * The answer to each of the form's questions, trimmed; empty answers are left out. Only the form's
 * own questions start an answer, so a "### heading" inside the note stays part of it.
 */
export function readForm(body: string): Map<string, string> {
  const text = `\n${body.replace(/\r\n?/g, "\n")}`;
  const starts = Object.values(FIELDS)
    .map((question) => ({ question, at: text.indexOf(`\n### ${question}\n`) }))
    .filter((q) => q.at >= 0)
    .sort((a, b) => a.at - b.at);
  const answers = new Map<string, string>();
  starts.forEach(({ question, at }, i) => {
    const answer = text.slice(at + question.length + 6, starts[i + 1]?.at ?? text.length).trim();
    if (answer && answer !== EMPTY) answers.set(question, answer);
  });
  return answers;
}

/** A short address from the title: lower case, letters and digits, words joined by hyphens. */
export function slug(title: string, fallback: string): string {
  const words = title
    .normalize("NFKD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, " ")
    .trim()
    .split(" ")
    .filter(Boolean);
  let out = "";
  for (const word of words) {
    const next = out ? `${out}-${word}` : word;
    if (next.length > 60) break;
    out = next;
  }
  return out || fallback;
}

/** Links that could run code on the site, or raw HTML, are refused: a note is Markdown only. */
function problems(text: string): string[] {
  const found: string[] = [];
  if (/<\s*[a-z!/?]/i.test(text.replace(/`[^`]*`/g, ""))) found.push("The note has HTML in it; please write it in Markdown only.");
  for (const [, url] of text.matchAll(/\]\(\s*<?([^)\s>]+)/g)) {
    if (!/^(https?:\/\/|\/|#)/i.test(url)) found.push(`The link "${url}" must start with https://, http:// or /.`);
  }
  return found;
}

export interface IssueNote {
  /** The note's file name, `<YYYY-MM-DD>-<slug>.md`. */
  file: string;
  content: string;
  title: string;
  author?: string;
  /** Where its numbers come from, for the PR's description. */
  sources?: string;
}

/**
 * The note an issue asks for, published at `now`: its title and text, signed with the opener's
 * handle unless the issue gives another name or asks for none. Errors say what to fix.
 */
export function noteFromIssue(
  issue: { number: number; body: string; login: string },
  now: Date,
): { note: IssueNote } | { errors: string[] } {
  const form = readForm(issue.body);
  const title = form.get(FIELDS.title)?.replace(/\s+/g, " ");
  const text = form.get(FIELDS.text);
  const errors: string[] = [];
  if (!title) errors.push(`The issue has no "${FIELDS.title}". Was it made with the form "Propose a note for the Control Room"?`);
  if (!text) errors.push(`The issue has no "${FIELDS.text}".`);
  if (text) errors.push(...problems(text));
  if (title && /[<>]/.test(title)) errors.push("The title has < or > in it; please leave them out.");
  if (errors.length || !title || !text) return { errors };

  const anonymous = /^- \[x\]/im.test(form.get(FIELDS.signature) ?? "");
  const name = form.get(FIELDS.author)?.replace(/\s+/g, " ");
  const author = anonymous ? undefined : (name ?? `@${issue.login}`);
  const date = now.toISOString().replace(/\.\d{3}Z$/, "Z");
  const file = `${date.slice(0, 10)}-${slug(title, `note-${issue.number}`)}.md`;
  const header = [`title: ${JSON.stringify(title)}`, `date: ${date}`, ...(author ? [`author: ${JSON.stringify(author)}`] : [])];
  const content = `---\n${header.join("\n")}\n---\n\n${text}\n`;
  return { note: { file, content, title, author, sources: form.get(FIELDS.sources) } };
}
