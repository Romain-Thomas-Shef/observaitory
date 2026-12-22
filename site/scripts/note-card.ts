/**
 * Draws a note's preview image (spec.md §8.2.1, §8.5) as the site's build would, so that `note.yml`
 * can show it in the note's PR before the note is published.
 *
 *   node scripts/note-card.ts <note file> <image.png>
 *
 * The card code imports files with Vite's `?raw`, so it is loaded through Vite, which Astro
 * already installs; nothing is added to the site's dependencies.
 */
import { readFileSync, writeFileSync } from "node:fs";
import { resolve } from "node:path";
import { createServer } from "vite";
import { parse } from "yaml";
import { readNote } from "../src/lib/controlroom.ts";

const [notePath, out] = process.argv.slice(2);
if (!notePath || !out) throw new Error("Usage: node scripts/note-card.ts <note file> <image.png>");
const [, header, text] = readFileSync(notePath, "utf8").match(/^---\n([\s\S]*?)\n---\n([\s\S]*)$/) ?? [];
if (header === undefined) throw new Error(`${notePath} has no front matter`);
// The same checks as the build, so the image is of a note the site accepts.
const note = readNote(resolve(notePath), parse(header), text);

// Run from `site/`, as the build is, since the card reads its fonts from there.
const server = await createServer({
  configFile: false,
  root: process.cwd(),
  logLevel: "error",
  appType: "custom",
  server: { middlewareMode: true, hmr: false },
  optimizeDeps: { noDiscovery: true, include: [] },
});
try {
  const { noteCard, toPng } = await server.ssrLoadModule("/src/og/card.ts");
  writeFileSync(out, toPng(noteCard(note.title, note.date)));
} finally {
  await server.close();
}
