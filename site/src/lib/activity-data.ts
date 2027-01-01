/** Reads the numbers of "Do submitters come back?" (spec.md §7.2). Only runs at build time. */
import { existsSync, readFileSync } from "node:fs";
import type { ActivePlatform, Activity } from "./activity";
import { dataKind, loadOverview } from "./data";
import { sourceColors } from "./overview";

/** Made-up numbers for the example data, labelled on the page like the rest of it. */
const example = (i: number, until: string): Activity => ({
  until,
  returns: [50, 32, 24, 20, 18, 17].slice(i).map((back, k) => ({ from: 4 * k + 1, to: 4 * k + 4, back: back - 6 * i, of: 100 - 8 * k })),
  groups: [
    { from: 1, to: 1, submitters: 50, contributions: 50 },
    { from: 2, to: 5, submitters: 30, contributions: 90 },
    { from: 6, to: 20, submitters: 15, contributions: 160 },
    { from: 21, to: null, submitters: 5 + i, contributions: 300 },
  ],
});

/** The largest platforms whose lists credit an account with every contribution (spec.md §8.4). */
const SHOWN = ["lefttosolve", "hexagon", "palomar", "skydex"];

/** The platforms compared that have numbers, the one with the most submitters first. */
export function loadActivity(): ActivePlatform[] {
  const overview = loadOverview();
  const colours = sourceColors(overview);
  const named = (key: string, name: string, activity: Activity): ActivePlatform => ({ ...activity, key, name, colour: colours.get(name) ?? "var(--ink)" });
  if (dataKind === "example")
    return overview.sources.slice(0, 4).map((s, i) => named(s.key, s.name, example(i, overview.snapshot)));
  const file = (key: string) => `../${dataKind === "official" ? "data" : "local-data"}/activity/${key}.json`;
  const size = (p: ActivePlatform) => p.groups.reduce((sum, g) => sum + g.submitters, 0);
  return overview.sources
    .filter((s) => SHOWN.includes(s.key) && existsSync(file(s.key)))
    .map((s) => {
      const { until, returns, groups }: Activity = JSON.parse(readFileSync(file(s.key), "utf-8"));
      return named(s.key, s.name, { until, returns, groups });
    })
    .sort((a, b) => size(b) - size(a));
}
