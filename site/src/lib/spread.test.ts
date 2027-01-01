import assert from "node:assert/strict";
import { test } from "node:test";
import { spread } from "./spread.ts";

test("positions far enough apart stay where they are", () => {
  assert.deepEqual(spread([10, 40, 90], 18, 100), [10, 40, 90]);
});

test("close positions move apart, in order", () => {
  assert.deepEqual(spread([10, 12, 13, 80], 18, 100), [10, 28, 46, 80]);
});

test("the last positions move back from the edge, without moving distant ones", () => {
  assert.deepEqual(spread([10, 95, 99], 18, 100), [10, 82, 100]);
});
