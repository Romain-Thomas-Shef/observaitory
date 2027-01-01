/** Draws the figures of a source's page from the JSON embedded in it. */
import * as Plot from "@observablehq/plot";
import { followUpWord, formatCount, formatDate, plural, threeDayAverage, type SourcePage } from "../lib/overview";
import { eventMarks, eventRow, placeEvents, TITLES_MIN_WIDTH } from "./events";

const page: SourcePage = JSON.parse(document.getElementById("source-data")!.textContent!);
const style = {
  background: "transparent",
  color: "var(--muted)",
  fontFamily: "var(--f-mono)",
  fontSize: "10.5px",
  overflow: "visible",
};
const tip = { fill: "var(--card)", stroke: "var(--ink)" };
const DAY = 86_400_000;
const noon = (day: string) => new Date(`${day}T12:00:00Z`);
const shift = (date: Date, days: number) => new Date(date.getTime() + days * DAY);

interface Panel {
  label: string;
  one: string;
  many: string;
  values: number[];
  color: string;
  height: number;
}
// The figure keeps the same height (#daily's min-height) with or without follow-ups.
const panels: Panel[] = [
  {
    label: "Contributions",
    one: "contribution",
    many: "contributions",
    // Every contribution, follow-ups included (spec §5.1); the panel below picks those out.
    values: page.newResults.map((n, i) => n + page.newFollowUps[i]),
    color: "var(--ink)",
    height: page.followUps > 0 ? 240 : 400,
  },
];
if (page.followUps > 0) {
  const word = followUpWord(page.steps);
  panels.push({
    label: `Of which ${word}s`,
    one: word,
    many: `${word}s`,
    values: page.newFollowUps,
    color: "var(--teal)",
    height: 160,
  });
}

let showEvents = false;
/** Figure 1 starts at the first day, or earlier if an event that shows comes before it. */
const firstDay = () =>
  new Date(Math.min(...[page.dates[0], ...(showEvents ? page.events.map((e) => e.date) : [])].map((d) => noon(d).getTime())));
const lastDay = noon(page.dates.at(-1)!);

/** Days to label from `from`: every day if there is room, otherwise evenly spread. */
function dayTicks(width: number, from: Date = noon(page.dates[0])): Date[] {
  const count = Math.round((lastDay.getTime() - from.getTime()) / DAY) + 1;
  const step = Math.ceil(count / Math.max(2, Math.floor(width / 90)));
  return Array.from({ length: Math.ceil(count / step) }, (_, i) => shift(from, i * step));
}
const dayLabel = (date: Date) =>
  date.toLocaleDateString("en-GB", { day: "numeric", month: "short", timeZone: "UTC" });

/** Event titles on the first panel (on narrow screens, numbers that refer to the list) and
 * a dashed line for each event across every panel. */
function drawDaily(width: number): Element[] {
  const withTitles = width >= TITLES_MIN_WIDTH;
  const plotWidth = width - 46 - 8;
  // An event before the first day would sit on the axis: leave about 14 pixels before it.
  const first = firstDay();
  const days = (lastDay.getTime() - first.getTime()) / DAY + 1;
  const room = first < noon(page.dates[0]) ? (14 / plotWidth) * days : 0;
  const domain: [Date, Date] = [shift(first, -0.5 - room), shift(lastDay, 0.5)];
  const news = showEvents ? page.events : [];
  const [start, end] = domain.map((d) => d.getTime());
  const events = placeEvents(news, start, end, plotWidth, true);
  // Circles are drawn over the bars, which would hide them; titles and lines under.
  const top = withTitles ? { under: eventMarks(events, true), over: [] } : { under: [], over: eventRow(news, start, end, plotWidth) };
  document.getElementById("events")?.classList.toggle("on-chart", withTitles);
  return panels.map((panel, i) =>
    drawPanel(panel, width, domain, i === 0 ? top : { under: eventLines(events), over: [] }),
  );
}

const eventLines = (events: { date: Date }[]) => [
  Plot.ruleX(events, { x: "date", stroke: "var(--text)", strokeOpacity: 0.45, strokeDasharray: "2 3" }),
];

function drawPanel(
  { label, one, many, values, color, height }: Panel,
  width: number,
  domain: [Date, Date],
  events: { under: Plot.Markish[]; over: Plot.Markish[] },
) {
  const averages = threeDayAverage(values);
  const days = page.dates.map((day, i) => ({
    date: noon(day),
    count: values[i],
    average: averages[i],
    title:
      `${formatDate(day)}\n${plural(values[i], one, many)}` +
      (averages[i] === null ? "" : `\n3-day average: ${formatCount(Math.round(averages[i]!))}`),
  }));
  return Plot.plot({
    width,
    height,
    marginLeft: 46,
    marginRight: 8,
    marginTop: 28,
    marginBottom: 26,
    style,
    x: {
      type: "utc",
      label: null,
      domain,
      ticks: dayTicks(width, firstDay()),
      tickFormat: dayLabel,
    },
    y: { label, grid: true, nice: true, ticks: height > 200 ? 5 : 3, tickFormat: formatCount },
    marks: [
      ...events.under,
      Plot.rectY(days, {
        x1: (d) => shift(d.date, -0.36),
        x2: (d) => shift(d.date, 0.36),
        y: "count",
        fill: color,
        fillOpacity: 0.55,
      }),
      Plot.lineY(days.filter((d) => d.average !== null), {
        x: "date",
        y: "average",
        stroke: "var(--gold)",
        strokeWidth: 2.2,
      }),
      ...events.over,
      Plot.tip(days, Plot.pointerX({ x: "date", y: "count", title: "title", ...tip })),
    ],
  });
}

function drawContributors(width: number, height: number) {
  const points = page.contributors.map(({ date, count }) => ({
    date: noon(date),
    count,
    title: `${formatDate(date)}\n${plural(count, "submitter")}`,
  }));
  return Plot.plot({
    width,
    height: Math.max(220, height),
    marginLeft: 40,
    marginRight: 14,
    marginTop: 28,
    marginBottom: 26,
    style,
    x: {
      type: "utc",
      label: null,
      // Submitters can start later than contributions: label only the days the line covers.
      ticks: dayTicks(width).filter((day) => day >= points[0].date),
      tickFormat: dayLabel,
    },
    y: { label: "Submitters", grid: true, zero: true, nice: true, ticks: 4, tickFormat: formatCount },
    marks: [
      Plot.lineY(points, { x: "date", y: "count", stroke: "var(--ink)", strokeWidth: 2.2 }),
      Plot.dot(points.slice(-1), { x: "date", y: "count", r: 3.5, fill: "var(--ink)" }),
      Plot.tip(points, Plot.pointerX({ x: "date", y: "count", title: "title", ...tip })),
    ],
  });
}

/**
 * Draws now, and again when the box changes size. The box is emptied first, so its
 * height is the room the layout gives it (as beside a long list of categories), not the
 * height of the last drawing. Returns a function that draws it again.
 */
function keepDrawn(id: string, draw: (width: number, height: number) => Element[]): () => void {
  const box = document.getElementById(id);
  if (!box) return () => {};
  let last = "";
  const redraw = () => {
    box.replaceChildren();
    box.replaceChildren(...draw(box.clientWidth, box.clientHeight));
    last = `${box.clientWidth}x${box.clientHeight}`;
  };
  new ResizeObserver(() => {
    if (`${box.clientWidth}x${box.clientHeight}` !== last) redraw();
  }).observe(box);
  return redraw;
}
const redrawDaily = keepDrawn("daily", (width) => drawDaily(width));
const eventsButton = document.getElementById("events-switch");
eventsButton?.addEventListener("click", () => {
  showEvents = !showEvents;
  eventsButton.setAttribute("aria-pressed", String(showEvents));
  document.getElementById("events")!.hidden = !showEvents;
  redrawDaily();
});
keepDrawn("contributors", (width, height) => [drawContributors(width, height)]);
