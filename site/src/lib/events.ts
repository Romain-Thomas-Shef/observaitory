/** AI events (spec.md §5.5). `data/events.yaml` is the only list: every figure reads it. */
import { parse } from "yaml";

const KINDS = ["model", "milestone", "tool", "counting"] as const;
const WEIGHTS = ["open", "closed"] as const;

export interface NewsEvent {
  /** The day it became public, as YYYY-MM-DD. */
  date: string;
  kind: (typeof KINDS)[number];
  title: string;
  url: string;
  /** For model releases only: whether the weights can be downloaded. */
  weights?: (typeof WEIGHTS)[number];
  /** For open-weight releases only: also shown on every figure. */
  everywhere?: boolean;
}

/** The events of `data/events.yaml`, oldest first. A mistake in the file stops the build. */
export function parseEvents(text: string): NewsEvent[] {
  const events = (parse(text) ?? []) as NewsEvent[];
  for (const { date, kind, title, url, weights, everywhere } of events) {
    const day = new Date(`${date}T00:00:00Z`);
    if (Number.isNaN(day.getTime()) || day.toISOString().slice(0, 10) !== date)
      throw new Error(`events.yaml: "${date}" is not a date (${title})`);
    if (!KINDS.includes(kind)) throw new Error(`events.yaml: unknown kind "${kind}" (${title})`);
    if (!title || !url) throw new Error(`events.yaml: the event of ${date} needs a title and a url`);
    if (kind === "model" ? !WEIGHTS.includes(weights!) : weights !== undefined)
      throw new Error(`events.yaml: only a model release has weights, open or closed (${title})`);
    if (everywhere !== undefined && (weights !== "open" || typeof everywhere !== "boolean"))
      throw new Error(`events.yaml: everywhere is only for an open-weight release (${title})`);
  }
  return events
    .map(({ date, kind, title, url, weights, everywhere }) => ({
      date,
      kind,
      title,
      url,
      ...(weights && { weights }),
      ...(everywhere && { everywhere }),
    }))
    .sort((a, b) => a.date.localeCompare(b.date));
}

/** Whether every figure shows it: all but open-weight releases, unless marked `everywhere`. */
export const shownEverywhere = (e: NewsEvent) => e.weights !== "open" || e.everywhere === true;

/** The events from `start` to `end`, both included. With no `start`, every event up to `end`. */
export const eventsBetween = (events: NewsEvent[], start: string | null, end: string) =>
  events.filter((e) => (start === null || e.date >= start) && e.date <= end);

/** An event longer than this before a source's first day says little about its start. */
const DAYS_BEFORE = 10;

/** For a source's page: the events from its first day on, and the last one in the 10 days before. */
export const eventsForSource = (events: NewsEvent[], start: string, end: string) => {
  const earliest = new Date(Date.parse(start) - DAYS_BEFORE * 86_400_000).toISOString().slice(0, 10);
  return [
    ...events.filter((e) => e.date >= earliest && e.date < start).slice(-1),
    ...eventsBetween(events, start, end),
  ];
};
