/** Picks the data the site is built from. Only runs at build time. */
import { existsSync, readFileSync, readdirSync } from "node:fs";
import { eventsBetween, eventsForSource, parseEvents, shownEverywhere } from "./events";
import { exampleOverview, exampleSourcePages } from "./example";
import type { Overview, SourcePage } from "./overview";

/** The pages' data, written before every build and dev server by `python -m pipeline.search`. */
const FOLDER = "public/data/pages";

/**
 * Official data unless OBSERVAITORY_DATA asks for `example` or `local`, or no official
 * snapshot exists yet. Anything but official data is labelled on every page.
 */
export const dataKind: "official" | "example" | "local" =
  process.env.OBSERVAITORY_DATA === "local"
    ? "local"
    : process.env.OBSERVAITORY_DATA !== "example" && existsSync("../data/runs.json")
      ? "official"
      : "example";

const read = (file: string) => JSON.parse(readFileSync(`${FOLDER}/${file}`, "utf-8"));

/** The front page's data, once sure that the files come from the data this site shows. */
function readOverview() {
  if (dataKind === "local" && !existsSync("../local-data/runs.json"))
    throw new Error(
      "No local data yet. In the main folder, run: uv run python -m pipeline.run --source skydex --local",
    );
  const overview = existsSync(`${FOLDER}/overview.json`) ? read("overview.json") : null;
  if (overview?.data !== dataKind)
    throw new Error(`No page files from the ${dataKind} data. In site/, run: npm run search -- --data ${dataKind}`);
  return overview;
}

/** AI events, with official and local data alike; the example data has its own made-up events. */
export const loadAllEvents = () => parseEvents(readFileSync("../data/events.yaml", "utf-8"));

/** The events every figure shows: open-weight releases only when marked `everywhere` (spec.md §5.5). */
export const loadEvents = () => loadAllEvents().filter(shownEverywhere);

export function loadOverview(): Overview {
  if (dataKind === "example") return exampleOverview;
  const overview = readOverview();
  return { ...overview, events: eventsBetween(loadEvents(), null, overview.snapshot) };
}

/** Every source, the one with the most results first. */
export function loadSourcePages(): SourcePage[] {
  if (dataKind === "example") return exampleSourcePages;
  readOverview();
  const events = loadEvents();
  return readdirSync(`${FOLDER}/sources`)
    .map((file): SourcePage => {
      const page = read(`sources/${file}`);
      return { ...page, events: eventsForSource(events, page.dates[0], page.snapshot) };
    })
    .sort((a, b) => b.cumulative.at(-1)! - a.cumulative.at(-1)!);
}
