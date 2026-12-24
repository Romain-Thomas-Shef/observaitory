import assert from "node:assert/strict";
import { test } from "node:test";
import { inView, MOST, pointSize, viewBox, WHOLE, within, zoomAt } from "./zoom.ts";

test("the whole map, and no further out", () => {
  assert.equal(viewBox(WHOLE), "-292 -151 584 302");
  assert.deepEqual(zoomAt(WHOLE, 0.5), WHOLE);
  assert.deepEqual(within({ x: 50, y: 20, k: 1 }), WHOLE);
});

test("the point under the pointer stays where it is", () => {
  const point: [number, number] = [100, -40];
  const once = zoomAt(WHOLE, 2, point);
  assert.deepEqual(once, { x: 50, y: -20, k: 2 });
  const back = zoomAt(once, 0.5, point);
  assert.deepEqual(back, WHOLE);
});

test("it stops at the map's edges and at the largest zoom", () => {
  assert.deepEqual(within({ x: 999, y: -999, k: 2 }), { x: 146, y: -75.5, k: 2 });
  assert.equal(zoomAt(WHOLE, 1000).k, MOST);
});

test("a point outside the window is not in view", () => {
  assert.equal(inView({ x: 0, y: 0, k: 4 }, [60, 0]), true);
  assert.equal(inView({ x: 0, y: 0, k: 4 }, [80, 0]), false);
  assert.equal(inView({ x: 0, y: 0, k: 4 }, [0, 40]), false);
});

test("points grow on the screen, but less than the map", () => {
  assert.equal(pointSize(2, 1), 2);
  assert.ok(pointSize(2, 16) * 16 > 2 && pointSize(2, 16) * 16 < 2 * 16);
});
