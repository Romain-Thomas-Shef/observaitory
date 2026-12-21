/** What tells two close titles apart, for the review page (spec.md §10.1). */

function fold(word: string): string {
  return word.normalize("NFKD").replace(/[^\p{L}\p{N}]/gu, "").toLowerCase();
}

/**
 * The words of `title` that `other` lacks, as written, ignoring case, accents and punctuation:
 * "Volume I" and "Volume II" differ in "I", which is easy to miss when reading.
 */
export function onlyIn(title: string, other: string): string[] {
  const theirs = new Set(other.split(/\s+/).map(fold));
  return title.split(/\s+/).filter((word) => fold(word) && !theirs.has(fold(word)));
}
