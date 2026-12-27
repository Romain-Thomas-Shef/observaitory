import assert from "node:assert/strict";
import { test } from "node:test";
import { addressOf } from "./address.ts";

const data = { until: "2026-12-23", batch: [[1, 2, 3, 4, 0]] };

test("a file keeps its address as long as its content is the same", () => {
  assert.match(addressOf("/data/a.json", data), /^\/data\/a\.json\?v=[0-9a-f]{12}$/);
  assert.equal(addressOf("/data/a.json", data), addressOf("/data/a.json", structuredClone(data)));
});

test("a change of the content changes the address, even on the same day", () => {
  assert.notEqual(addressOf("/data/a.json", data), addressOf("/data/a.json", { ...data, batch: [[1, 2, 3, 4, 0, 1]] }));
});
