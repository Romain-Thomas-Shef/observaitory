import assert from "node:assert/strict";
import { test } from "node:test";
import { onlyIn } from "./titles.ts";

test("only the words one title lacks are shown, ignoring case, accents and punctuation", () => {
  const a = "Supersymmetric Analysis of a Random Band Matrix, Volume I";
  const b = "Supersymmetric analysis of a random band matrix: Volume II";
  assert.deepEqual(onlyIn(a, b), ["I"]);
  assert.deepEqual(onlyIn(b, a), ["II"]);
  assert.deepEqual(onlyIn("Pólya inequality", "Polya Inequality"), []);
  assert.deepEqual(onlyIn("A - B", "A B"), []);
});
