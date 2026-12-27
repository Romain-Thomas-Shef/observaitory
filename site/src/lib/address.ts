/** Addresses of data files that pages ask for. Only runs at build time. */
import { createHash } from "node:crypto";

/** The file's address with a mark that changes with its content, so that a new page never reads an
 * older copy kept by the browser (spec.md §8.4). */
export function addressOf(path: string, content: unknown): string {
  return `${path}?v=${createHash("sha256").update(JSON.stringify(content)).digest("hex").slice(0, 12)}`;
}
