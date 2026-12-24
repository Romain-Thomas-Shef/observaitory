/** The sky map's data (spec.md §8.4). Only runs at build time. */
import { existsSync, readFileSync } from "node:fs";
import { dataKind, loadOverview } from "./data";

/** A contribution: title, link, source (index), day, and for a follow-up listed with its
 * result's objects the row of that result (-2 for any other follow-up, -1 for a result). */
export type Row = [string, string, number, string, number];
/** An object: name (or null), RA, Dec, galactic l and b in degrees, category and catalogue
 * (indices), results, and its contributions (indices into `rows`, newest first). */
export type SkyObject = [string | null, number, number, number, number, number, number, number, number[]];
/** An object in a batch's table: RA, Dec, l, b, its batch's row and category (index), and the
 * catalogue (index) of its name, with the name when the table gives one. */
export type BatchObject = [number, number, number, number, number, number, number, string | null];

export interface Sky {
  until: string;
  sources: { key: string; name: string }[];
  categories: string[];
  catalogues: string[];
  /** Astronomy contributions, and how many of them are on the map. */
  total: number;
  placed: number;
  /** Results, with those of the Solar System, how many of them name a catalogue, and how many name each, most first. */
  results: number;
  naming: number;
  named: [string, number][];
  rows: Row[];
  objects: SkyObject[];
  batch: BatchObject[];
}

/** Written before every build and dev server by `python -m pipeline.search`. */
const FILE = "public/data/sky/sky.json";

export function loadSky(): Sky {
  if (dataKind === "example") return exampleSky();
  if (!existsSync(FILE)) throw new Error("No sky map file. In site/, run: npm run search");
  return JSON.parse(readFileSync(FILE, "utf-8"));
}

/** Made-up points from the example sources, the same on every build. */
function exampleSky(): Sky {
  const overview = loadOverview();
  const sources = overview.sources.slice(0, 1).map(({ key, name }) => ({ key, name }));
  let seed = 7;
  const random = () => (seed = (seed * 16807) % 2147483647) / 2147483647;
  const rows: Row[] = [];
  const objects: SkyObject[] = [];
  for (let i = 0; i < 300; i++) {
    const ra = random() * 360;
    const dec = (Math.asin(2 * random() - 1) * 180) / Math.PI;
    const day = overview.dates.at(-1 - Math.floor(i / 25)) ?? overview.snapshot;
    rows.push([`Example contribution ${i + 1}`, "#", 0, day, -1]);
    const own = i % 12 === 11 ? [i - 1, i] : [i];
    objects.push([`Example object ${i + 1}`, ra, dec, ra, dec, i % 4, i % 3, own.length, own]);
  }
  return {
    until: overview.snapshot,
    sources,
    categories: ["Category A", "Category B", "Category C", "Category D", "None"],
    catalogues: ["Catalogue A", "Catalogue B", "Other", "None"],
    total: 400,
    placed: 300,
    results: 400,
    naming: 310,
    named: [["Catalogue A", 220], ["Catalogue B", 130], ["Catalogue C", 45]],
    rows,
    objects,
    batch: [],
  };
}
