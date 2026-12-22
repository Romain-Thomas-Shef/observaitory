/** The Control Room's notes (spec.md §8.5), read from `src/control-room/*.md` when the site builds. */
import { readNote, sortNotes, type Note } from "./controlroom";

interface NoteFile {
  frontmatter: Record<string, unknown>;
  compiledContent: () => string | Promise<string>;
}

const files = import.meta.glob<NoteFile>("../control-room/*.md", { eager: true });

/** Every note, newest first. */
export async function loadNotes(): Promise<Note[]> {
  const notes = await Promise.all(
    Object.entries(files).map(async ([path, file]) => readNote(path, file.frontmatter, await file.compiledContent())),
  );
  return sortNotes(notes);
}
