/** The data of "Open-weight models" (spec.md §8.4). Only runs at build time. */
import { existsSync, readFileSync } from "node:fs";
import { dataKind, loadAllEvents, loadOverview } from "./data";
import { eventsBetween, type NewsEvent } from "./events";

/** Contributions naming a model, those naming open-weight models only, and those naming them beside closed ones. */
export type Counts = [number, number, number];

export interface OpenModel {
  name: string;
  company: string;
  contributions: number;
  /** The page where its maker offers the weights. */
  weights: string;
  licence: string | null;
}

export interface OpenWeights {
  until: string;
  min: number;
  /** Mondays, UTC. */
  weeks: string[];
  /** Every source together, by week. */
  all: Counts[];
  sources: { key: string; name: string; counts: Counts }[];
  models: OpenModel[];
  /** AI events within the weeks, open-weight releases included; read from `data/events.yaml`. */
  events: NewsEvent[];
}

/** Written before every build and dev server by `python -m pipeline.search`. */
const FILE = "public/data/ai/open.json";

export function loadOpenWeights(): OpenWeights {
  if (dataKind === "example") return exampleOpen();
  if (!existsSync(FILE)) throw new Error("No open-weights file. In site/, run: npm run search");
  const data = JSON.parse(readFileSync(FILE, "utf-8"));
  if (!data.weeks.length) return { ...data, min: 20, sources: [], models: [], events: [] };
  return { ...data, events: eventsBetween(loadAllEvents(), data.weeks[0], data.until) };
}

/** Made-up weeks, the same on every build. */
function exampleOpen(): OpenWeights {
  const overview = loadOverview();
  const weeks: string[] = [];
  const start = Date.UTC(2026, 8, 7);
  for (let i = 0; i < 14; i++) weeks.push(new Date(start + i * 7 * 86400000).toISOString().slice(0, 10));
  const all = weeks.map((_, i): Counts => [200 + 40 * i, 2 + ((i * 7) % 9), 1 + ((i * 5) % 4)]);
  const sum = (j: 0 | 1 | 2) => all.reduce((a, r) => a + r[j], 0);
  return {
    until: overview.snapshot,
    min: 20,
    weeks,
    all,
    sources: overview.sources.slice(0, 1).map(({ key, name }) => ({ key, name, counts: [sum(0), sum(1), sum(2)] })),
    models: [{ name: "Model A", company: "Company A", contributions: sum(1) + sum(2), weights: "https://example.org/", licence: "Licence A" }],
    events: [],
  };
}
