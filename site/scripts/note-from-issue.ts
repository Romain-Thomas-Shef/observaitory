/**
 * Run by `note.yml` (spec.md §8.5, §10): reads the issue from the event GitHub gives the workflow,
 * writes the note's file in `src/control-room/`, and the description of its pull request; or, if
 * the issue cannot be a note, the comment that says why. Nothing from the issue reaches a shell:
 * it is read from the event's file and written to files, and the outputs are only the file's name
 * and whether it worked.
 *
 *   node scripts/note-from-issue.ts <event.json> <folder for the PR description or comment>
 */
import { appendFileSync, existsSync, readFileSync, writeFileSync } from "node:fs";
import { noteFromIssue } from "../src/lib/noteissue.ts";

const [eventPath, outDir] = process.argv.slice(2);
if (!eventPath || !outDir) throw new Error("Usage: node scripts/note-from-issue.ts <event.json> <folder>");
const { issue } = JSON.parse(readFileSync(eventPath, "utf8"));
const output = (line: string) => (process.env.GITHUB_OUTPUT ? appendFileSync(process.env.GITHUB_OUTPUT, `${line}\n`) : console.log(line));

const result = noteFromIssue({ number: issue.number, body: issue.body ?? "", login: issue.user.login }, new Date());
if ("errors" in result) {
  writeFileSync(
    `${outDir}/comment.md`,
    `This issue could not be turned into a note:\n\n${result.errors.map((e) => `- ${e}`).join("\n")}\n\nOnce it is fixed, remove the label \`publish note\` and add it again.\n`,
  );
  output("ok=false");
  process.exit(0);
}

const { note } = result;
const folder = new URL("../src/control-room/", import.meta.url);
// Two notes with the same title on the same day get different names.
let file = note.file;
for (let n = 2; existsSync(new URL(file, folder)); n++) file = note.file.replace(/\.md$/, `-${n}.md`);
writeFileSync(new URL(file, folder), note.content);

const signed = note.author ? `signed ${note.author.startsWith("@") ? `\`${note.author}\`` : `"${note.author}"`}` : "with no name, as asked";
writeFileSync(
  `${outDir}/pr.md`,
  [
    `Closes #${issue.number}.`,
    "",
    `The note proposed in #${issue.number}, ${signed}, as \`site/src/control-room/${file}\`. It is dated now, when the issue was approved.`,
    "",
    "Before merging, check its text, its links and its numbers (spec.md §8.5).",
    "",
    "### Where its numbers come from, as the issue says",
    "",
    note.sources ?? "_Not given._",
    "",
    `Written by note.yml (run ${process.env.GITHUB_RUN_ID ?? "local"}).`,
    "",
  ].join("\n"),
);
output("ok=true");
output(`file=${file}`);
