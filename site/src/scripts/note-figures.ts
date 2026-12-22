/** Draws the figures of a Control Room note from the JSON inside each (spec.md §8.5). */
import * as Plot from "@observablehq/plot";
import { formatCount, formatDate } from "../lib/overview";

const style = {
  background: "transparent",
  color: "var(--muted)",
  fontFamily: "var(--f-mono)",
  fontSize: "10.5px",
  overflow: "visible",
};

function draw(box: HTMLElement): void {
  const { dates, values }: { dates: string[]; values: number[] } = JSON.parse(box.querySelector("script")!.textContent!);
  const points = dates.map((day, i) => ({ date: new Date(`${day}T00:00:00Z`), n: values[i], title: `${formatDate(day)}\n${formatCount(values[i])} unique contributions` }));
  const width = box.clientWidth;
  const plot = Plot.plot({
    width,
    height: 300,
    marginTop: 16,
    marginLeft: 52,
    marginBottom: 30,
    style,
    x: { type: "utc", label: null, ticks: width < 520 ? 3 : 6 },
    y: { domain: [0, Math.max(...values) * 1.05], ticks: 5, tickFormat: formatCount, grid: true, label: "Unique contributions" },
    marks: [
      Plot.areaY(points, { x: "date", y: "n", fill: "var(--s1)", fillOpacity: 0.12 }),
      Plot.lineY(points, { x: "date", y: "n", stroke: "var(--s1)", strokeWidth: 2.2 }),
      Plot.dot(points, Plot.pointer({ x: "date", y: "n", r: 3.5, fill: "var(--text)" })),
      Plot.tip(points, Plot.pointer({ x: "date", y: "n", title: "title", fill: "var(--card)", stroke: "var(--ink)" })),
    ],
  });
  box.querySelector("svg, figure")?.remove();
  box.append(plot);
}

const boxes = [...document.querySelectorAll<HTMLElement>("[data-figure]")];
for (const box of boxes) {
  draw(box);
  let width = box.clientWidth;
  new ResizeObserver(() => {
    if (box.clientWidth !== width) {
      width = box.clientWidth;
      draw(box);
    }
  }).observe(box);
}
