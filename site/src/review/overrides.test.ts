import assert from "node:assert/strict";
import { test } from "node:test";
import { parse } from "yaml";
import { addReview, decidedPairs, removeReview, type Review } from "./overrides.ts";

const same: Review = { action: "match", records: ["aixiv:1", "palomar:2"], score: 99.3, day: "2026-12-21" };

test("a review is added as a match or a split with its reason", () => {
  const text = addReview("", same);
  assert.deepEqual(parse(text), [
    {
      action: "match",
      records: ["aixiv:1", "palomar:2"],
      reason: "Title proposal, score 99.3; reviewed as same work on 2026-12-21.",
    },
  ]);
  assert.match(text, /^- action: match\n  records: \[aixiv:1, palomar:2\]\n/);
  const split = addReview(text, { ...same, action: "split" });
  assert.equal(parse(split).length, 1, "a second review of a pair replaces the first");
  assert.equal(parse(split)[0].action, "split");
});

test("entries written by hand and their comments are kept", () => {
  const before = "# Removed on request\n- action: exclude\n  records: [aixiv:9]\n  date: 2026-12-20\n";
  const after = addReview(before, same);
  assert.ok(after.startsWith("# Removed on request\n- action: exclude"));
  assert.equal(removeReview(after, ["palomar:2", "aixiv:1"]), before);
});

test("an exclusion is never undone by the review page", () => {
  const text = "- action: exclude\n  records: [aixiv:1, palomar:2]\n  date: 2026-12-20\n";
  assert.equal(removeReview(text, ["aixiv:1", "palomar:2"]), text);
  assert.equal(decidedPairs(text).size, 0);
});

test("decided pairs are found in either order, and the last undo leaves an empty file", () => {
  const text = addReview("", same);
  assert.deepEqual([...decidedPairs(text)], ["aixiv:1 palomar:2"]);
  assert.equal(removeReview(text, ["palomar:2", "aixiv:1"]), "");
});
