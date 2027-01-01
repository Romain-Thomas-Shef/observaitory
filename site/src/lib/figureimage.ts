/** What the downloaded image of a figure is made of (spec.md §8.2.6). No browser needed here. */

/** One font file of a stylesheet, and the characters it holds. */
export interface FontFile {
  css: string;
  url: string;
  range: [number, number][];
}

/** The font files of a stylesheet, such as the one of Google Fonts. */
export function fontFiles(stylesheet: string): FontFile[] {
  return [...stylesheet.matchAll(/@font-face\s*\{[^}]*\}/g)].flatMap(([css]) => {
    const url = css.match(/url\(["']?(https:[^"')]+)["']?\)/)?.[1];
    if (!url) return [];
    const list = css.match(/unicode-range:\s*([^;}]+)/)?.[1] ?? "U+0-10FFFF";
    const range = list.split(",").map((part): [number, number] => {
      const [from, to] = part.trim().replace(/^U\+/i, "").split("-");
      // "U+4??" stands for U+400 to U+4FF.
      return [parseInt(from.replaceAll("?", "0"), 16), parseInt((to ?? from).replaceAll("?", "F"), 16)];
    });
    return [{ css, url, range }];
  });
}

/** Whether a font file holds at least one character of the text. */
export function holds(font: FontFile, text: string): boolean {
  return [...new Set(text)].some((c) => font.range.some(([from, to]) => c.codePointAt(0)! >= from && c.codePointAt(0)! <= to));
}

/** The name of the file: the site, the page, the figure's number if the page has several, and the last day of data. */
export function fileName(path: string, figure: string | undefined, day: string): string {
  const page = path.split("/").filter(Boolean).at(-1) ?? "contributions";
  return ["observaitory", page, figure && `figure-${figure}`, day].filter(Boolean).join("-") + ".png";
}

/** Most pixels of an image: some browsers draw nothing above about 16.7 million. */
const MOST_PIXELS = 16_000_000;

/** How many pixels to draw for each pixel on the screen: at least 2, and about 2,000 across on a phone. */
export function imageScale(width: number, height: number): number {
  return Math.min(Math.max(2, 2000 / width), Math.sqrt(MOST_PIXELS / (width * height)));
}
