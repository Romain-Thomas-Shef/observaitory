import assert from "node:assert/strict";
import { test } from "node:test";
import { fresh } from "./fresh.ts";

const page = "https://observaitory.org/observations/sky/";

test("each version of the site has its own address for a preview", () => {
  assert.equal(fresh(page, "e9ac6c4e2f77cb3a7193"), `${page}?v=e9ac6c4`);
  assert.notEqual(fresh(page, "e9ac6c4e2f77cb3a7193"), fresh(page, "032fb355b5bf5f3ba429"));
});

test("without a version the address is left as it is", () => {
  assert.equal(fresh(page, undefined), page);
});
