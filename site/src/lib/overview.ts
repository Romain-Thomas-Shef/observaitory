/** Shape of the data behind the front page, and the text derived from it. */
import type { NewsEvent } from "./events";

export interface Overview {
  snapshot: string;
  /** When the data was last fetched, as an ISO time. Missing in the example data. */
  fetchedAt?: string;
  /** The sources that keep the last day back, when others were read more recently. */
  behind?: { sources: string[]; lastRead: string };
  /** One entry per daily snapshot; each source's counts follow the same order. */
  dates: string[];
  sources: {
    key: string;
    name: string;
    field: string;
    cumulative: number[];
    /** Left out when the source gives no count of contributors. */
    contributors?: number;
    /** Most of its papers are imports, and its contributors are only those of its own papers. */
    imports?: boolean;
  }[];
  /**
   * Unique contributions across all sources at the end of each day, a work listed on several
   * counting once (spec.md §7).
   */
  unique?: number[];
  /** Unique contributions that first appeared on each day, those withdrawn since included. */
  uniqueNew?: number[];
  /** In date order; not in the file, read from `data/events.yaml` (spec.md §5.5). */
  events: NewsEvent[];
}

/** Shape of the data behind one source's page. */
export interface SourcePage {
  key: string;
  name: string;
  field: string;
  homepage: string;
  about: string | null;
  counting: string | null;
  licence: string | null;
  /** Caption of the areas figure: how the source's results are sorted into areas. */
  areas: string | null;
  /** The last full day. */
  snapshot: string;
  fetchedAt: string;
  /** Every day since the first result. The three lists below follow the same order. */
  dates: string[];
  cumulative: number[];
  /** AI events from the first day on, and the last one in the 10 days before it, oldest first. */
  events: NewsEvent[];
  newResults: number[];
  newFollowUps: number[];
  /** Results withdrawn or removed so far. They are not in the total. */
  withdrawn: number;
  followUps: number;
  /** Its follow-ups are the steps of a proof, and called so (`followUpWord`). */
  steps?: boolean;
  contributors: { date: string; count: number }[];
  subfields: { name: string; count: number }[];
  /** Contributions with no category, even from what they follow up: a bar of their own. */
  withoutCategory?: number;
  /** For a source that also lists papers published elsewhere. */
  imports?: {
    /** Contributions published at the source, and those it added from elsewhere. */
    own: number;
    imported: number;
    /** Different authors named on all its papers, once counted. */
    authors?: number;
    /** Where the source explains it. */
    explained: string;
  };
  /** How this source meets the others: copies of works, and shared problems (spec.md §6). */
  acrossSources?: {
    copies: { source: string; count: number }[];
    sharedProblems: number;
  };
  /** Contributions by the AI they declare, for this source only (spec.md §7.1). */
  declaredAi?: {
    total: number;
    /** Contributions that name an AI, known to our list or not. */
    stated: number;
    models: { name: string; company: string; count: number }[];
    tools: { name: string; company: string; count: number }[];
    /** Contributions naming an AI that our list does not know. */
    other: number;
    /** Contributions that say AI was used but name no model (or tool). */
    noModel: number;
    noTool: number;
    /** Contributions that mention no AI. */
    noAi: number;
    /** Where the source declares it, for the caption. */
    where?: string | null;
  };
  /** Contributions drawn at random, steps and follow-ups left out; the page shows a few. */
  sample: { title: string; url: string; date: string; followUps: number }[];
}

/** Average of each day with the day before and the day after. The first and last days have none. */
export const threeDayAverage = (values: number[]): (number | null)[] =>
  values.map((v, i) => (i < 1 || i >= values.length - 1 ? null : (values[i - 1] + v + values[i + 1]) / 3));

export const plural = (n: number, one: string, many = `${one}s`): string =>
  `${formatCount(n)} ${n === 1 ? one : many}`;

/** What a platform's follow-ups are called: on some they are the steps of a proof, posted before it. */
export const followUpWord = (steps: boolean | undefined): string => (steps ? "step" : "follow-up");

/** "4 contributions, 3 of them follow-ups": a total, and how many of it respond to another, or
 * are steps towards one. */
export function contributionsText(total: number, followUps: number, word = "follow-up"): string {
  const counted = plural(total, "contribution");
  if (followUps === 0) return counted;
  if (followUps === total) return `${counted}, ${total === 1 ? `a ${word}` : `all ${word}s`}`;
  return `${counted}, ${followUps === 1 ? `1 of them a ${word}` : `${formatCount(followUps)} of them ${word}s`}`;
}

export const formatCount = (n: number): string => n.toLocaleString("en-GB");

export const formatDate = (iso: string): string =>
  new Date(`${iso}T00:00:00Z`).toLocaleDateString("en-GB", {
    day: "numeric",
    month: "long",
    year: "numeric",
    timeZone: "UTC",
  });

/** Why every figure stops earlier than it should, or null when all platforms are up to date. */
export function behindText({ behind, snapshot }: Pick<Overview, "behind" | "snapshot">): string | null {
  if (!behind) return null;
  const names = new Intl.ListFormat("en-GB", { type: "conjunction" }).format(behind.sources);
  const were = behind.sources.length === 1 ? "was" : "were";
  return `${names} ${were} last read on ${formatDate(behind.lastRead)}, so every figure stops on ${formatDate(snapshot)}.`;
}

/** How much a source grew over the last `days` daily snapshots. */
export const growth = (cumulative: number[], days: number): number =>
  (cumulative.at(-1) ?? 0) - (cumulative.at(-1 - days) ?? 0);

/** The front page's numbers across platforms (spec.md §8.1): the unique total, and the new ones
 * on the last day. */
export const uniqueStats = ({ unique, uniqueNew }: Pick<Overview, "unique" | "uniqueNew">) => ({
  total: unique?.at(-1) ?? 0,
  today: uniqueNew?.at(-1) ?? 0,
});

/** The `n` sources with the most results, largest first. */
export const largestSources = (data: Overview, n: number): Overview["sources"] =>
  data.sources
    .toSorted((a, b) => (b.cumulative.at(-1) ?? 0) - (a.cumulative.at(-1) ?? 0))
    .slice(0, n);

/** "+12", "−3" or "no change" */
export const formatChange = (n: number): string =>
  n === 0 ? "no change" : `${n > 0 ? "+" : "−"}${formatCount(Math.abs(n))}`;

/** How many sources the front page shows as cells. */
export const HIGHLIGHTED = 5;

/** How many series colours the tokens define (`--s1` …). Beyond that, colours repeat. */
export const SERIES_COLOURS = 10;

/**
 * A colour for each source, the same in the cells and in Figure 1. Each source prefers a
 * fixed colour from its place in the data, so it usually keeps it when another source enters
 * or leaves. With more sources than colours, they are reused, and the names tell lines apart.
 */
export function sourceColors(data: Overview): Map<string, string> {
  const free = new Set(Array.from({ length: SERIES_COLOURS }, (_, i) => i));
  const colors = new Map<string, string>();
  data.sources.forEach((source, index) => {
    const preferred = index % SERIES_COLOURS;
    const slot = free.has(preferred) || free.size === 0 ? preferred : Math.min(...free);
    free.delete(slot);
    colors.set(source.name, `var(--s${slot + 1})`);
  });
  return colors;
}

/** The same day `n` months before `day` (UTC), or the last day of that month if it is shorter. */
export function monthsBefore(day: string, n: number): number {
  const [year, month, date] = day.split("-").map(Number);
  const length = new Date(Date.UTC(year, month - n, 0)).getUTCDate();
  return Date.UTC(year, month - 1 - n, Math.min(date, length));
}

/** The powers of ten from the one at or below `low` up to the one at or below `high`. */
export function powersOfTen(low: number, high: number): number[] {
  const first = Math.floor(Math.log10(low));
  const last = Math.floor(Math.log10(high));
  return Array.from({ length: last - first + 1 }, (_, i) => 10 ** (first + i));
}

/** The date ranges offered on Figure 1, in months: only those shorter than the data. */
export const rangesFor = (data: Pick<Overview, "dates">, months = [6, 3, 1]): number[] =>
  months.filter((n) => monthsBefore(data.dates.at(-1)!, n) > Date.parse(data.dates[0]));
