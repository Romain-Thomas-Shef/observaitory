/**
 * The decisions of the review page in data/overrides.yaml (spec.md §6.2, §10.1). The file is
 * edited as a YAML document, so entries and comments written by hand stay as they are.
 */
import { isMap, isSeq, parseDocument, type Document } from "yaml";

// Ids on one line without padding, as written by hand: `records: [a:1, b:2]`.
const FORMAT = { lineWidth: 0, flowCollectionPadding: false };

export type Decision = "match" | "split";

/** One review: the two records, and the proposal's score. */
export interface Review {
  action: Decision;
  records: [string, string];
  score: number;
  /** The day of the review, as YYYY-MM-DD. */
  day: string;
}

function samePair(records: unknown, pair: readonly string[]): boolean {
  return (
    Array.isArray(records) &&
    records.length === 2 &&
    pair.every((id) => records.includes(id))
  );
}

function entries(doc: Document): { action?: string; records?: unknown }[] {
  const json = doc.toJS() ?? [];
  if (!Array.isArray(json)) throw new Error("overrides.yaml is not a list");
  return json;
}

function load(text: string): Document {
  const doc = parseDocument(text.trim() ? text : "[]");
  if (doc.errors.length) throw doc.errors[0];
  if (!isSeq(doc.contents)) throw new Error("overrides.yaml is not a list");
  // A new file is a list of entries, one below the other.
  if (!text.trim()) doc.contents.flow = false;
  return doc;
}

/** Every pair already decided by a match or a split, as "a b" with the ids sorted. */
export function decidedPairs(text: string): Set<string> {
  const pairs = new Set<string>();
  for (const entry of entries(load(text))) {
    if (entry.action !== "match" && entry.action !== "split") continue;
    const ids = (entry.records as string[]) ?? [];
    for (let i = 0; i < ids.length; i++)
      for (let j = i + 1; j < ids.length; j++) pairs.add(pairKey([ids[i], ids[j]]));
  }
  return pairs;
}

export function pairKey(pair: readonly string[]): string {
  return [...pair].sort().join(" ");
}

/** The file with this review added, or replacing an earlier review of the same pair. */
export function addReview(text: string, review: Review): string {
  const doc = load(removeReview(text, review.records));
  const what = review.action === "match" ? "same work" : "different works";
  const entry = doc.createNode({
    action: review.action,
    records: review.records,
    reason: `Title proposal, score ${review.score}; reviewed as ${what} on ${review.day}.`,
  });
  const records = isMap(entry) ? entry.get("records", true) : undefined;
  if (isSeq(records)) records.flow = true;
  (doc.contents as { add(node: unknown): void }).add(entry);
  return doc.toString(FORMAT);
}

/** The file without the match or split of exactly this pair. Other entries are kept. */
export function removeReview(text: string, pair: readonly string[]): string {
  if (!text.trim()) return "";
  const doc = load(text);
  const list = entries(doc);
  const before = list.length;
  for (let i = list.length - 1; i >= 0; i--) {
    const { action, records } = list[i];
    if ((action === "match" || action === "split") && samePair(records, pair)) doc.deleteIn([i]);
  }
  if (isSeq(doc.contents) && doc.contents.items.length === before) return text;
  return isSeq(doc.contents) && doc.contents.items.length ? doc.toString(FORMAT) : "";
}
