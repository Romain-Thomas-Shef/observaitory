import assert from "node:assert/strict";
import { test } from "node:test";
import { fileName, fontFiles, holds, imageScale } from "./figureimage.ts";

const SHEET = `/* latin-ext */
@font-face { font-family: 'A'; src: url(https://fonts.example/ext.woff2) format('woff2'); unicode-range: U+0100-02BA, U+1E00-1E9F; }
/* latin */
@font-face { font-family: 'A'; src: url(https://fonts.example/latin.woff2) format('woff2'); unicode-range: U+0000-00FF, U+2191, U+4??; }
@font-face { font-family: 'B'; src: local('B'); }`;

test("the font files of a stylesheet, with the characters they hold", () => {
  const [ext, latin, ...others] = fontFiles(SHEET);
  assert.equal(others.length, 0); // a font with no file is left out
  assert.equal(ext.url, "https://fonts.example/ext.woff2");
  assert.deepEqual(latin.range, [[0, 0xff], [0x2191, 0x2191], [0x400, 0x4ff]]);
});

test("only the font files the text needs are kept", () => {
  const needed = (text: string) => fontFiles(SHEET).filter((f) => holds(f, text)).map((f) => f.url.split("/").at(-1));
  assert.deepEqual(needed("The board"), ["latin.woff2"]);
  assert.deepEqual(needed("Erdős"), ["ext.woff2", "latin.woff2"]);
  assert.deepEqual(needed("数"), []);
});

test("the file is named after the page, the figure and the day", () => {
  assert.equal(fileName("/observations/erdos/", undefined, "2026-12-31"), "observaitory-erdos-2026-12-31.png");
  assert.equal(fileName("/platforms/skydex/", "2", "2026-12-31"), "observaitory-skydex-figure-2-2026-12-31.png");
  assert.equal(fileName("/", undefined, "2026-12-31"), "observaitory-contributions-2026-12-31.png");
});

test("the image is sharp, and never too large for a browser to draw", () => {
  assert.equal(imageScale(1080, 700), 2);
  assert.equal(imageScale(400, 800), 5);
  const scale = imageScale(414, 9000);
  assert.ok(414 * scale * 9000 * scale <= 16_000_001);
});
