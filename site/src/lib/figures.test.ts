import assert from "node:assert/strict";
import { test } from "node:test";
import { catalogueColour, categoryColour, CONTRIBUTION_BINS, contributionColour, contributionsOn, skyRadius } from "./figures.ts";

test("a problem's contributions are added over platforms, steps included", () => {
  assert.equal(contributionsOn([[6, 390, 388], [2, 1, 0]]), 391);
});

test("every number of contributions has one colour, and the ranges leave no gap", () => {
  CONTRIBUTION_BINS.slice(1).forEach(([from], i) => assert.equal(from, CONTRIBUTION_BINS[i][1] + 1));
  assert.equal(contributionColour(1), CONTRIBUTION_BINS[0][2]);
  assert.equal(contributionColour(20), CONTRIBUTION_BINS[2][2]);
  assert.equal(contributionColour(4624), CONTRIBUTION_BINS[4][2]);
});

test("the sky map's colours follow names, whatever their order", () => {
  const one = ["Compact objects", "Exoplanets", "Extragalactic", "None"];
  const other = ["Exoplanets", "New", "Extragalactic", "Compact objects", "None"];
  for (const name of one) assert.equal(categoryColour(one, one.indexOf(name)), categoryColour(other, other.indexOf(name)));
  assert.equal(new Set(other.map((_, i) => categoryColour(other, i))).size, other.length);
});

test("a catalogue that takes the place of another takes a colour that is not shown", () => {
  const names = ["Gaia", "Euclid", "TIC", "TOI", "Roman", "TYC", "WISE", "AT / SN", "Other", "None"];
  assert.equal(catalogueColour(names, 1), catalogueColour(["HD"], 0));
  assert.equal(new Set(names.map((_, i) => catalogueColour(names, i))).size, names.length);
});

test("an object's point grows with its contributions, from two and from four", () => {
  const radii = [1, 2, 3, 4, 20].map(skyRadius);
  assert.ok(radii[0] < radii[1] && radii[1] === radii[2] && radii[2] < radii[3] && radii[3] === radii[4]);
});
