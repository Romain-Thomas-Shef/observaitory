/** The data of "Mathematics, by area" and "Computer science, by area" (spec.md §8.4). */

export interface Areas {
  until: string;
  /** Contributions counted, and how many areas arXiv has. */
  total: number;
  known: number;
  /** Code, arXiv's name, contributions, and those of the last 7 days; most first. */
  areas: [string, string, number, number][];
  /** Contributions counted from each platform, most first. */
  sources: [string, number][];
  /** Later postings of a work already counted. */
  copies: number;
  /** Contributions in the field that give no area, by platform, most first. */
  noArea: [string, number][];
  /** Left to Solve proofs left out: marked "Uncategorised", or with subjects only in other fields. */
  uncategorised: number;
  elsewhere: number;
  unmatched: string[];
  /** Left to Solve's subjects with another name than their area: subject, code, area. */
  list: [string, string, string][];
}

/** How strongly a tile is shaded, from 4% to 95%, in proportion to its count: the largest area is
 * nearly solid and the smallest nearly blank. */
export function shade(count: number, largest: number): number {
  if (largest <= 0) return 95;
  return Math.round(4 + (91 * Math.max(0, Math.min(count, largest))) / largest);
}

/** "43%", "6.1%", "<0.1%" */
export function share(count: number, total: number): string {
  const p = (100 * count) / Math.max(1, total);
  return p < 0.1 ? "<0.1%" : p < 10 ? `${p.toFixed(1)}%` : `${Math.round(p)}%`;
}

/** Made-up areas, the same on every build. */
export function exampleAreas(until: string): Areas {
  const areas: [string, string, number, number][] = Array.from({ length: 12 }, (_, i) => [
    `math.E${String.fromCharCode(65 + i)}`,
    `Example area ${i + 1}`,
    Math.round(4000 / (i + 1) ** 1.4),
    Math.round(400 / (i + 1) ** 1.6),
  ]);
  return {
    until,
    total: 5000,
    known: 32,
    areas,
    sources: [["Example platform", 5000]],
    copies: 12,
    noArea: [["Example platform", 40]],
    uncategorised: 30,
    elsewhere: 8,
    unmatched: [],
    list: [["Example subject", "math.EA", "Example area 1"]],
  };
}
