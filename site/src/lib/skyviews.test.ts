import assert from "node:assert/strict";
import { test } from "node:test";
import type { BatchObject, Row, SkyObject } from "./sky.ts";
import { counts, lists, narrow, select } from "./skyviews.ts";

const row = (day: string): Row => ["A title", "#", 0, day, -1];
const object = (results: number, rows: number[]): SkyObject => [null, 0, 0, 0, 0, 0, 0, results, rows];
const data = {
  rows: [row("2026-12-21"), row("2026-12-21"), row("2026-12-20"), row("2026-12-19")],
  // Old with new work; new; studied three times; one result and its follow-ups.
  objects: [object(2, [0, 3]), object(1, [1]), object(3, [2, 3, 3]), object(1, [2, 3])],
  batch: [[0, 0, 0, 0, 1, 0, 3, null], [0, 0, 0, 0, 2, 0, 2, "TIC 1"]] as BatchObject[],
};

test("every object is in the first view", () => {
  assert.deepEqual(select(data, "all"), { objects: [0, 1, 2, 3], batch: [0, 1] });
});

test("objects with more than one contribution, follow-ups counted, come most results first", () => {
  assert.deepEqual(select(data, "more"), { objects: [2, 0, 3], batch: [] });
});

test("an observing programme's field is not an object with contributions", () => {
  const field: SkyObject = ["Roman WFI program 1049", 0, 0, 0, 0, 0, 0, 4, [0, 1, 2, 3]];
  assert.deepEqual(select({ ...data, objects: [field, ...data.objects] }, "more").objects, [3, 1, 4]);
});

test("the latest additions are new to the map, not old objects with new work", () => {
  assert.deepEqual(select(data, "latest"), { objects: [1], batch: [0], day: "2026-12-21" });
});

test("a map with no object has empty views", () => {
  assert.deepEqual(select({ rows: [], objects: [], batch: [] }, "latest"), { objects: [], batch: [], day: "" });
});

test("a group of the legend keeps its own objects", () => {
  const kinds = { ...data, objects: data.objects.map((o, i) => o.with(5, i % 2).with(6, 2) as SkyObject) };
  const all = select(kinds, "all");
  assert.equal(narrow(kinds, all, "category", null), all);
  assert.deepEqual(narrow(kinds, all, "category", 1), { objects: [1, 3], batch: [] });
  assert.deepEqual(narrow(kinds, all, "category", 0), { objects: [0, 2], batch: [0, 1] });
  assert.deepEqual(narrow(kinds, all, "catalogue", 2), { objects: [0, 1, 2, 3], batch: [1] });
  assert.deepEqual(narrow(kinds, all, "catalogue", "lists"), { objects: [], batch: [0, 1] });
});

test("the numbers of the legend count both kinds of points", () => {
  const kinds = { ...data, objects: data.objects.map((o, i) => o.with(5, i % 2).with(6, 2) as SkyObject) };
  const all = select(kinds, "all");
  assert.deepEqual([...counts(kinds, all, "category")], [[0, 4], [1, 2]]);
  assert.deepEqual([...counts(kinds, all, "catalogue")], [[2, 5], [3, 1]]);
  assert.deepEqual([...counts(kinds, { ...all, batch: [] }, "category")], [[0, 2], [1, 2]]);
});

test("lists come with their number of objects, longest first", () => {
  const batch = [1, 2, 2].map((row) => [0, 0, 0, 0, row, 0, 0, null]) as BatchObject[];
  assert.deepEqual(lists({ ...data, batch }, [0, 1, 2]), [[2, 2], [1, 1]]);
});
