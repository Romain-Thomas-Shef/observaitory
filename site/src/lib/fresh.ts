/** Social networks keep a page's preview by its address, and its image by the image's address, for
 * days. A mark that changes with each version of the site makes them read both again (spec.md §8.2.1). */
export function fresh(url: string, commit: string | undefined): string {
  if (!commit) return url; // a dev server or a test build
  const marked = new URL(url);
  marked.searchParams.set("v", commit.slice(0, 7));
  return marked.href;
}
