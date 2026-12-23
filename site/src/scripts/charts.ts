/** Draws Figure 1 from the JSON embedded in the page. */
import * as Plot from "@observablehq/plot";
import { formatCount, formatDate, monthsBefore, powersOfTen, sourceColors, type Overview } from "../lib/overview";
import { EVENT_ROW, eventMarks, placeEvents } from "./events";

const data: Overview = JSON.parse(document.getElementById("overview-data")!.textContent!);
const colors = sourceColors(data);
const style = {
  background: "transparent",
  color: "var(--muted)",
  fontFamily: "var(--f-mono)",
  fontSize: "10.5px",
  overflow: "visible",
};

interface Point {
  date: Date;
  results: number;
  source: string;
  title: string;
}
// A log scale cannot show zero, so days before a source's first result are left out.
const points: Point[] = data.sources.flatMap(({ name, cumulative }) =>
  data.dates.flatMap((day, i) =>
    cumulative[i] > 0
      ? [
          {
            date: new Date(`${day}T00:00:00Z`),
            results: cumulative[i],
            source: name,
            title: `${name}\n${formatDate(day)}\n${formatCount(cumulative[i])} contributions`,
          },
        ]
      : [],
  ),
);

const HEIGHT = 410;
const MARGIN = { top: 24, bottom: 34, left: 46 };
/** The least distance between two line names, in pixels. */
const LABEL_GAP = 15;
const SVG = "http://www.w3.org/2000/svg";
/** Below this width, names at the line ends squeeze the lines: a key under the figure names them. */
const NAMES_MIN_WIDTH = 560;

/** While events show, the chart starts at the first of them if it comes before the data. */
const firstDay = Math.min(Date.parse(data.dates[0]), ...data.events.map((e) => Date.parse(e.date)));
const lastDay = Date.parse(data.dates.at(-1)!);

let scale: "log" | "linear" = "log";
let showEvents = false;
/** The last months up to the last day, or every day of data. */
let months: number | "all" = "all";
/** Platforms whose line the reader has turned off. */
const hidden = new Set<string>();

/** The first and last day of the chart, as times. */
function span(): [number, number] {
  if (months !== "all") return [monthsBefore(data.dates.at(-1)!, months), lastDay];
  return [showEvents ? firstDay : Date.parse(data.dates[0]), lastDay];
}

/** Turns a platform's line off or on, and keeps the focus on its name. */
function toggle(name: string): void {
  if (hidden.has(name)) hidden.delete(name);
  // At least one line stays on.
  else if (hidden.size < data.sources.length - 1) hidden.add(name);
  else return;
  drawGrowth(growth);
  growth.querySelector<HTMLElement | SVGElement>(`[data-source="${CSS.escape(name)}"]`)?.focus();
}

/** Makes a platform's name a switch for its line. */
function asSwitch(element: HTMLElement | SVGElement, name: string): void {
  const on = !hidden.has(name);
  element.dataset.source = name;
  element.setAttribute("aria-pressed", String(on));
  element.addEventListener("click", () => toggle(name));
}

/**
 * Names each line at its end. Names that would overlap are spread apart, up or down, and a
 * short leader joins a moved name to its line. Each name turns its line off and on.
 */
function nameLines(plot: SVGSVGElement & Plot.Plot, marginTop: number, last: number): void {
  const x = plot.scale("x")!.apply(new Date(`${data.dates[last]}T00:00:00Z`)) as number;
  const y = plot.scale("y")!;
  const bottom = HEIGHT - MARGIN.bottom;
  const labels = data.sources
    .filter((s) => s.cumulative[last] > 0)
    // A line that is off may end outside the vertical scale: its name stays at the edge.
    .map((s) => ({
      name: s.name,
      end: Math.min(bottom, Math.max(marginTop, y.apply(s.cumulative[last]) as number)),
      at: 0,
    }))
    .sort((a, b) => a.end - b.end);
  let previous = -Infinity;
  for (const label of labels) previous = label.at = Math.max(label.end, previous + LABEL_GAP);
  let next = bottom + LABEL_GAP;
  for (const label of labels.toReversed()) next = label.at = Math.min(label.at, next - LABEL_GAP);
  let above = marginTop - LABEL_GAP;
  for (const label of labels) above = label.at = Math.max(label.at, above + LABEL_GAP);

  const group = document.createElementNS(SVG, "g");
  group.setAttribute("text-anchor", "start");
  for (const { name, end, at } of labels) {
    const color = colors.get(name)!;
    const off = hidden.has(name);
    if (!off && Math.abs(at - end) > 2) {
      const leader = document.createElementNS(SVG, "path");
      leader.setAttribute("d", `M${x + 3},${end} L${x + 9},${at}`);
      leader.setAttribute("stroke", color);
      leader.setAttribute("fill", "none");
      group.append(leader);
    }
    const text = document.createElementNS(SVG, "text");
    text.setAttribute("x", String(x + 12));
    text.setAttribute("y", String(at));
    text.setAttribute("dy", "0.32em");
    text.setAttribute("fill", color);
    text.setAttribute("class", "switch");
    text.setAttribute("role", "button");
    text.setAttribute("tabindex", "0");
    text.style.filter = "var(--label)";
    text.textContent = name;
    asSwitch(text, name);
    text.addEventListener("keydown", (e) => {
      if (e.key !== "Enter" && e.key !== " ") return;
      e.preventDefault();
      toggle(name);
    });
    group.append(text);
  }
  plot.append(group);
}

/** The names of the lines, largest source first, in a key under the figure. Each turns its line off and on. */
function lineKey(): HTMLElement {
  const key = document.createElement("ul");
  key.className = "key";
  for (const { name } of data.sources.toSorted((a, b) => b.cumulative.at(-1)! - a.cumulative.at(-1)!)) {
    const item = document.createElement("li");
    const button = document.createElement("button");
    button.type = "button";
    const swatch = document.createElement("i");
    swatch.style.background = colors.get(name)!;
    button.append(swatch, name);
    asSwitch(button, name);
    item.append(button);
    key.append(item);
  }
  return key;
}

function drawGrowth(box: HTMLElement): void {
  const width = box.clientWidth;
  const withNames = width >= NAMES_MIN_WIDTH;
  const longestName = Math.max(...data.sources.map((s) => s.name.length));
  const marginRight = withNames ? longestName * 6.5 + 18 : 12;
  const [start, end] = span();
  const last = data.dates.findLastIndex((day) => Date.parse(day) <= end);
  // Events keep their number in the list below, so the ones drawn still match it.
  const inRange = data.events
    .map((event, i) => ({ ...event, number: String(i + 1) }))
    .filter((event) => Date.parse(event.date) >= start && Date.parse(event.date) <= end);
  const plotWidth = width - MARGIN.left - marginRight;
  const events = showEvents ? placeEvents(inRange, start, end, plotWidth, false) : [];
  document.querySelectorAll<HTMLLIElement>("#events li").forEach((item) => {
    const day = Date.parse(item.querySelector("time")!.dateTime);
    item.hidden = day < start || day > end;
  });
  // The vertical scale fits the days and lines shown.
  const shown = points.filter((p) => p.date.getTime() >= start && p.date.getTime() <= end && !hidden.has(p.source));
  const values = shown.map((p) => p.results);
  const max = values.length > 0 ? Math.max(...values) : 10;
  const powers = powersOfTen(values.length > 0 ? Math.min(...values) : 1, max);
  const low = powers[0] < max ? powers[0] : powers[0] / 10;
  const eventRows = Math.max(0, ...events.map((e) => e.row + 1));
  const marginTop = MARGIN.top + eventRows * EVENT_ROW;
  const plot = Plot.plot({
    width,
    height: HEIGHT,
    marginTop,
    marginBottom: MARGIN.bottom,
    marginLeft: MARGIN.left,
    marginRight,
    style,
    x: {
      type: "utc",
      label: null,
      ticks: width < 520 ? 3 : 8,
      domain: [new Date(start), new Date(end)],
    },
    y: {
      type: scale,
      domain: [scale === "log" ? low : 0, max],
      // Over a short range there may be too few powers of ten to read the scale by.
      ticks: scale === "linear" ? 6 : powers.length >= 3 ? powers : 5,
      tickFormat: formatCount,
      grid: true,
      label: "Contributions",
    },
    marks: [
      // Numbers at every width: with this many events, titles on the chart would cross the lines.
      ...eventMarks(events, false),
      Plot.lineY(shown, {
        x: "date",
        y: "results",
        z: "source",
        stroke: (p: Point) => colors.get(p.source),
        strokeWidth: 2.2,
      }),
      Plot.dot(shown, Plot.pointer({ x: "date", y: "results", r: 3.5, fill: "var(--text)" })),
      Plot.tip(
        shown,
        Plot.pointer({ x: "date", y: "results", title: "title", fill: "var(--card)", stroke: "var(--ink)" }),
      ),
    ],
  });
  if (withNames) nameLines(plot as SVGSVGElement & Plot.Plot, marginTop, last);
  box.replaceChildren(...(withNames ? [plot] : [plot, lineKey()]));
}

const growth = document.getElementById("growth")!;
const buttons = document.querySelectorAll<HTMLButtonElement>("[data-scale]");
buttons.forEach((button) =>
  button.addEventListener("click", () => {
    scale = button.dataset.scale === "linear" ? "linear" : "log";
    buttons.forEach((b) => b.setAttribute("aria-pressed", String(b === button)));
    drawGrowth(growth);
  }),
);

const ranges = document.querySelectorAll<HTMLButtonElement>("[data-range]");
ranges.forEach((button) =>
  button.addEventListener("click", () => {
    months = button.dataset.range === "all" ? "all" : Number(button.dataset.range);
    ranges.forEach((b) => b.setAttribute("aria-pressed", String(b === button)));
    drawGrowth(growth);
  }),
);

const eventsButton = document.getElementById("events-switch");
eventsButton?.addEventListener("click", () => {
  showEvents = !showEvents;
  eventsButton.setAttribute("aria-pressed", String(showEvents));
  document.getElementById("events-box")!.hidden = !showEvents;
  drawGrowth(growth);
});

let lastWidth = 0;
new ResizeObserver(() => {
  if (growth.clientWidth === lastWidth) return;
  lastWidth = growth.clientWidth;
  drawGrowth(growth);
}).observe(growth);
