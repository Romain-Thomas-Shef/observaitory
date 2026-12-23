/** AI events drawn on a time figure (spec §5.5): the front page's and each source's. */
import * as Plot from "@observablehq/plot";
import { spread } from "../lib/spread";

export interface NewsEvent {
  date: string;
  title: string;
  url: string;
}

/** An event with, when only some are drawn, the number it has in the full list. */
type Numbered = NewsEvent & { number?: string };

export const EVENT_ROW = 20;
/** Below this width, titles do not fit on the chart: numbers refer to the list instead. */
export const TITLES_MIN_WIDTH = 700;
const CHARACTER_WIDTH = 6.4;

/** The least distance between two vertical titles, in pixels. */
const VERTICAL_GAP = 15;

/**
 * Places each event's title vertically along its line, across the plot. Titles of close events
 * are nudged apart so they never overlap; their lines stay at the true date.
 */
function placeVertical(news: Numbered[], start: number, end: number, plotWidth: number) {
  const span = end - start;
  const events = news.map((event, i) => ({
    ...event,
    number: event.number ?? String(i + 1),
    x: ((Date.parse(event.date) - start) / span) * plotWidth,
  }));
  const sorted = events.toSorted((a, b) => a.x - b.x);
  const at = new Map<(typeof events)[number], number>();
  let last = -Infinity;
  for (const e of sorted) {
    last = Math.max(e.x, last + VERTICAL_GAP);
    at.set(e, last);
  }
  // Pull back from the right edge if the nudges pushed titles past it.
  const over = Math.max(0, last - plotWidth);
  return sorted.map((e) => ({
    date: new Date(`${e.date}T00:00:00Z`),
    title: e.title,
    url: e.url,
    number: e.number,
    row: 0,
    flip: false,
    dx: at.get(e)! - over - e.x,
  }));
}

/** Places each event's title, or on narrow screens its number in a row above its line. */
export function placeEvents(
  news: Numbered[],
  start: number,
  end: number,
  plotWidth: number,
  withTitles: boolean,
) {
  if (withTitles) return placeVertical(news, start, end, plotWidth);
  const span = end - start;
  const placed: { from: number; to: number; row: number }[] = [];
  return news
    .map((event, i) => ({ ...event, number: event.number ?? String(i + 1) }))
    .reverse()
    .map(({ date, title, url, number }) => {
      const x = ((Date.parse(date) - start) / span) * plotWidth;
      const width = title.length * CHARACTER_WIDTH + 6;
      // Near the right edge, the title goes to the left of its line.
      const flip = withTitles && x + width > plotWidth;
      const [from, to] = withTitles ? (flip ? [x - width, x] : [x, x + width]) : [x - 10, x + 10];
      const taken = new Set(placed.filter((p) => to + 8 > p.from && from - 8 < p.to).map((p) => p.row));
      // The lowest free row, so close events do not climb away from the chart.
      let row = 0;
      while (taken.has(row)) row++;
      placed.push({ from, to, row });
      return {
        date: new Date(`${date}T00:00:00Z`),
        title,
        url,
        number,
        row,
        flip,
        dx: 0,
      };
    });
}

export function eventMarks(events: ReturnType<typeof placeEvents>, withTitles: boolean) {
  const marks = events.map((event) => {
    const dy = -11 - event.row * EVENT_ROW;
    const place = { x: "date", frameAnchor: "top" as const, dy };
    const line = Plot.ruleX([event], {
      x: "date",
      insetTop: withTitles ? dy - 6 : dy + 8,
      stroke: "var(--text)",
      strokeOpacity: 0.45,
      strokeDasharray: "2 3",
    });
    if (withTitles) {
      return [
        Plot.ruleX([event], {
          x: "date",
          stroke: "var(--text)",
          strokeOpacity: 0.45,
          strokeDasharray: "2 3",
        }),
        Plot.text([event], {
          x: "date",
          frameAnchor: "top",
          dy: 4,
          dx: event.dx,
          rotate: -90,
          text: "title",
          href: "url",
          textAnchor: "end",
          lineAnchor: "middle",
          fill: "var(--text)",
          stroke: "var(--card)",
          strokeWidth: 5,
        }),
      ];
    }
    return [
      line,
      Plot.dot([event], { ...place, r: 8, fill: "var(--card)", stroke: "var(--text)", strokeOpacity: 0.6 }),
      Plot.text([event], { ...place, text: "number", title: "title", lineAnchor: "middle", fill: "var(--text)" }),
    ];
  });
  // Every line first, so that none crosses the number of another event.
  return [...marks.map(([line]) => line), ...marks.flatMap(([, ...rest]) => rest)];
}

/** The least distance between the centres of two circles in a row, in pixels. */
const CIRCLE_GAP = 19;
const CIRCLE_Y = 11;
/** A circle further than this from its line is hard to follow: two rows are used instead. */
const CIRCLE_REACH = 40;

/**
 * The numbers of events in one row, just inside the top of the plot: circles of close events sit
 * side by side, and each one's dashed line leads from it to the event's day. Where they are too many
 * for that, as on a phone, they alternate between two rows.
 */
export function eventRow(news: NewsEvent[], start: number, end: number, plotWidth: number): Plot.Markish[] {
  const perPixel = (end - start) / plotWidth;
  const events = news
    .map((event, i) => ({ ...event, number: String(i + 1), x: (Date.parse(event.date) - start) / perPixel }))
    .sort((a, b) => a.x - b.x);
  const xs = events.map((e) => e.x);
  const inRows = (rows: number) => spread(xs, CIRCLE_GAP / rows, plotWidth - 8);
  const rows = inRows(1).every((x, i) => Math.abs(x - xs[i]) <= CIRCLE_REACH) ? 1 : 2;
  const at = inRows(rows);
  const circles = events.map((e, i) => ({ ...e, day: new Date(e.date), circle: new Date(start + at[i] * perPixel), y: CIRCLE_Y + (i % rows) * CIRCLE_GAP }));
  const bend = CIRCLE_Y + (rows - 1) * CIRCLE_GAP + 20;
  const lines: Plot.RenderFunction = (_index, scales, _values, { marginTop, height, marginBottom }) => {
    const g = document.createElementNS("http://www.w3.org/2000/svg", "g");
    for (const { day, circle, y } of circles) {
      const path = document.createElementNS("http://www.w3.org/2000/svg", "path");
      const [from, to] = [scales.x!(circle), scales.x!(day)];
      path.setAttribute("d", `M${from},${marginTop + y + 8}L${to},${marginTop + bend}V${height - marginBottom}`);
      g.append(path);
    }
    g.setAttribute("style", "fill:none;stroke:var(--text);stroke-opacity:0.45;stroke-dasharray:2 3");
    return g;
  };
  return [
    lines,
    ...circles.flatMap((e) => {
      const place = { x: "circle", frameAnchor: "top" as const, dy: e.y };
      return [
        Plot.dot([e], { ...place, r: 8, fill: "var(--card)", stroke: "var(--text)", strokeOpacity: 0.6 }),
        Plot.text([e], { ...place, text: "number", title: "title", lineAnchor: "middle", fill: "var(--text)" }),
      ];
    }),
  ];
}
