import assert from "node:assert/strict";
import { test } from "node:test";
import { formatShare, groupText, summaryText, times } from "./activity.ts";

const groups = [
  { from: 1, to: 1, submitters: 90, contributions: 90 },
  { from: 2, to: 5, submitters: 9, contributions: 30 },
  { from: 21, to: null, submitters: 1, contributions: 880 },
];

test("shares below one percent keep a decimal", () => {
  assert.equal(formatShare(7, 1000), "0.7%");
  assert.equal(formatShare(530, 1000), "53%");
  assert.equal(formatShare(0, 1000), "0%");
  assert.equal(formatShare(0, 0), "0%");
});

test("groups are named in words", () => {
  assert.deepEqual(groups.map(times), ["once", "2 to 5 times", "21 times or more"]);
});

test("a group's text joins its submitters and their contributions", () => {
  const platform = { name: "Skydex", groups };
  assert.equal(groupText(platform, 0), "90 submitters (90%) posted once, making 90 contributions: 9% of all on Skydex.");
  assert.equal(groupText(platform, 2), "1 submitter (1%) posted 21 times or more, making 880 contributions: 88% of all on Skydex.");
  assert.equal(summaryText(platform), "1% of submitters made 88% of the contributions.");
});
