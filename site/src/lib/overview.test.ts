import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import {
  behindText,
  contributionsText,
  monthsBefore,
  powersOfTen,
  rangesFor,
  SERIES_COLOURS,
  sourceColors,
  type Overview,
  uniqueStats,
} from "./overview.ts";

const snapshot = "2026-12-17";
const behind = (...sources: string[]) => ({ snapshot, behind: { sources, lastRead: "2026-12-18" } });

test("says which platform keeps the figures back", () => {
  assert.equal(
    behindText(behind("Hexagon")),
    "Hexagon was last read on 18 December 2026, so every figure stops on 17 December 2026.",
  );
  assert.match(behindText(behind("Hexagon", "Skydex", "aiXiv"))!, /^Hexagon, Skydex and aiXiv were last read on/);
});

test("counts follow-ups as contributions", () => {
  assert.equal(contributionsText(4, 0), "4 contributions");
  assert.equal(contributionsText(1_204, 1_000), "1,204 contributions, 1,000 of them follow-ups");
  assert.equal(contributionsText(4, 1), "4 contributions, 1 of them a follow-up");
  assert.equal(contributionsText(3, 3), "3 contributions, all follow-ups");
  assert.equal(contributionsText(1, 1), "1 contribution, a follow-up");
  assert.equal(contributionsText(75, 74, "step"), "75 contributions, 74 of them steps");
});

test("says nothing when every platform is up to date", () => {
  assert.equal(behindText({ snapshot }), null);
});

test("gives each platform a colour of its own, and every colour exists", () => {
  const sources = Array.from({ length: SERIES_COLOURS }, (_, i) => ({ name: `Platform ${i}` }));
  const colours = [...sourceColors({ sources } as Overview).values()];
  assert.equal(new Set(colours).size, SERIES_COLOURS);
  const tokens = readFileSync(new URL("../styles/tokens.css", import.meta.url), "utf8");
  const hex = (name: string): string => {
    const value = tokens.match(new RegExp(`  --${name}: (.+);`))![1];
    const ref = value.match(/^var\(--(.+)\)$/);
    return ref ? hex(ref[1]) : value;
  };
  assert.equal(new Set(colours.map((c) => hex(c.slice(6, -1)))).size, SERIES_COLOURS);
});

test("a date range starts the same day some months before, or at the end of a shorter month", () => {
  const day = (t: number) => new Date(t).toISOString().slice(0, 10);
  assert.equal(day(monthsBefore("2026-12-20", 1)), "2026-11-20");
  assert.equal(day(monthsBefore("2026-12-20", 6)), "2026-06-20");
  assert.equal(day(monthsBefore("2026-03-31", 1)), "2026-02-28");
  assert.equal(day(monthsBefore("2026-02-15", 3)), "2025-11-15");
});

test("only date ranges shorter than the data are offered", () => {
  assert.deepEqual(rangesFor({ dates: ["2026-01-31", "2026-12-20"] }), [6, 3, 1]);
  assert.deepEqual(rangesFor({ dates: ["2026-10-01", "2026-12-20"] }), [1]);
  assert.deepEqual(rangesFor({ dates: ["2026-12-01", "2026-12-20"] }), []);
});

test("log ticks are the powers of ten between the smallest and largest values shown", () => {
  assert.deepEqual(powersOfTen(1, 39_775), [1, 10, 100, 1_000, 10_000]);
  assert.deepEqual(powersOfTen(1_000, 1_000), [1_000]);
  assert.deepEqual(powersOfTen(250, 12_000), [100, 1_000, 10_000]);
});

test("works out the numbers across platforms from the unique series", () => {
  assert.deepEqual(uniqueStats({ unique: [3, 5, 9], uniqueNew: [3, 2, 4] }), { total: 9, today: 4 });
});
