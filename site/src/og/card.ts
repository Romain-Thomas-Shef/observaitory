/**
 * Link preview images (spec.md §8.2.1): drawn as SVG, turned into 1200×630 PNG at build time.
 * Only runs at build time; nothing here reaches the browser.
 */
import type { ActivePlatform } from "../lib/activity";
import { Resvg } from "@resvg/resvg-js";
import { dataKind } from "../lib/data";
import { companies, layout, type AiPairs } from "../lib/aipairs";
import type { OpenWeights } from "../lib/openweights";
import type { AiWeeks } from "../lib/aiweeks";
import { shade, type Areas } from "../lib/areas";
import type { Board } from "../lib/erdos";
import {
  categoryColour,
  companyColours,
  eclipticLine,
  contributionColour, contributionsOn,
  project,
  SEQUENCE_BINS,
  SKY_R,
  skyGrid,
  skyOutline,
  skyRadius,
} from "../lib/figures";
import type { Strip } from "../lib/oeis";
import type { Sky } from "../lib/sky";
import { addDays, daysBetween, type Platform } from "../lib/submitters";
import logoSource from "../components/Logo.astro?raw";
import tokensCss from "../styles/tokens.css?raw";
import { formatChange, formatCount, growth, type Overview, type SourcePage } from "../lib/overview";
import { cardTitle, stamp } from "../lib/controlroom";

const W = 1200;
const H = 630;
const PAD = 64;

/** The colours come from the site's tokens, so they stay in one place. The cards use the dark theme, the first block. */
const tokens: Record<string, string> = (() => {
  const raw = Object.fromEntries([...tokensCss.split("}")[0].matchAll(/--([\w-]+):\s*([^;]+);/g)].map((m) => [m[1], m[2].trim()]));
  const resolve = (value: string): string => {
    const ref = value.match(/^var\(--([\w-]+)\)$/);
    return ref ? resolve(raw[ref[1]]) : value;
  };
  return Object.fromEntries(Object.entries(raw).map(([k, v]) => [k, resolve(v)]));
})();
/** `var(--s3)` → `#d3a865` */
export const colour = (cssVar: string): string => tokens[cssVar.match(/--([\w-]+)/)?.[1] ?? ""] ?? tokens.ink;

const HEAD = "Quattrocento";
const MONO = "JetBrains Mono";
/** Relative to `site/`, where the build runs; kept in the repository so CI renders the same. */
const FONT_FILES = ["Quattrocento-Regular.ttf", "Quattrocento-Bold.ttf", "JetBrainsMono.ttf"].map((f) => `src/og/fonts/${f}`);

const escape = (s: string) => s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");

/** "18 DEC 2026" */
const shortDate = (iso: string) =>
  new Date(`${iso}T00:00:00Z`)
    .toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" })
    .toUpperCase();

const mono = (x: number, y: number, text: string, fill = tokens.muted, anchor = "start", size = 20) =>
  `<text x="${x}" y="${y}" font-family="${MONO}" font-size="${size}" letter-spacing="2" fill="${fill}" text-anchor="${anchor}">${escape(text)}</text>`;

/** Example and local data are labelled, as on the page. */
const dataLabel = () => {
  if (dataKind !== "example" && dataKind !== "local") return "";
  const text = dataKind === "example" ? "EXAMPLE DATA" : "LOCAL TEST";
  const w = text.length * 13.2 + 28;
  const x = (W - w) / 2;
  return `<rect x="${x}" y="${PAD + 12}" width="${w}" height="36" rx="4" fill="${tokens.wash}" stroke="${tokens.gold}"/>
    ${mono(W / 2, PAD + 37, text, tokens.gold, "middle", 20)}`;
};

/** The site's logo, taken from its component so that there is one drawing of it. */
const logo = (x: number, y: number, size: number): string => {
  const shape = logoSource.match(/<svg[^>]*>([\s\S]*?)<\/svg>/)?.[1];
  if (!shape) throw new Error("No drawing found in Logo.astro");
  const coloured = shape
    .replace('class="planet"', `fill="${tokens.ink}"`)
    .replace('class="ring"', `stroke="${tokens.gold}"`);
  return `<g transform="translate(${x} ${y}) scale(${size / 24})">${coloured}</g>`;
};

/** The card, its logo and wordmark, top-right note and footer; `body` fills the rest. A card that
 * shows no data (`data` false) never carries the example or local data label. */
function frame(topRight: string, footerLeft: string, body: string, data = true): string {
  return `<svg xmlns="http://www.w3.org/2000/svg" width="${W}" height="${H}" viewBox="0 0 ${W} ${H}">
  <rect width="${W}" height="${H}" fill="${tokens.paper}"/>
  <rect x="24.5" y="24.5" width="${W - 49}" height="${H - 49}" rx="4" fill="${tokens.card}" stroke="${tokens.ink}" stroke-opacity="0.2"/>
  ${logo(PAD - 2, PAD + 1, 52)}
  <text x="${PAD + 64}" y="${PAD + 40}" font-family="${HEAD}" font-weight="700" font-size="38" fill="${tokens.ink}">The observ<tspan fill="${tokens.gold}">AI</tspan>tory</text>
  ${mono(W - PAD, PAD + 36, topRight, tokens.muted, "end")}
  ${data ? dataLabel() : ""}
  ${body}
  <line x1="${PAD}" x2="${W - PAD}" y1="${H - 104.5}" y2="${H - 104.5}" stroke="${tokens.ink}" stroke-opacity="0.2"/>
  ${mono(PAD, H - 64, footerLeft)}
  ${mono(W - PAD, H - 64, "observaitory.org", tokens.ink, "end")}
</svg>`;
}

/** A polyline through `values`, scaled into the box. */
function line(values: number[], x: number, y: number, w: number, h: number, max = Math.max(...values, 1), log = false) {
  const f = (v: number) => (log ? Math.log10(1 + v) / Math.log10(1 + max) : v / max);
  const n = Math.max(values.length - 1, 1);
  return values.map((v, i) => `${(x + (i / n) * w).toFixed(1)},${(y + h - f(v) * h).toFixed(1)}`).join(" ");
}

export function sourceCard(page: SourcePage): string {
  const total = page.cumulative.at(-1) ?? 0;
  const week = growth(page.cumulative, 7);
  const body = `
  <text x="${PAD}" y="250" font-family="${HEAD}" font-size="68" letter-spacing="-2" fill="${tokens.text}">${escape(page.name)}</text>
  <text x="${PAD - 4}" y="420" font-family="${HEAD}" font-weight="700" font-size="164" letter-spacing="-6" fill="${tokens.text}">${formatCount(total)}</text>
  <text x="${PAD}" y="476" font-family="${HEAD}" font-size="34" fill="${tokens.ink}">${total === 1 ? "contribution" : "contributions"} · <tspan fill="${tokens.gold}">${escape(formatChange(week))}</tspan> in 7 days</text>
  <polyline points="${line(page.cumulative, 820, 250, 316, 210)}" fill="none" stroke="${tokens.gold}" stroke-width="4" stroke-linejoin="round" stroke-linecap="round"/>
  <line x1="820" x2="1136" y1="460.5" y2="460.5" stroke="${tokens.ink}" stroke-opacity="0.2"/>`;
  return frame(page.field.toUpperCase(), `DATA UP TO ${shortDate(page.snapshot)} · UPDATED DAILY`, body);
}

export function overviewCard(data: Overview, largest: Overview["sources"], colours: Map<string, string>): string {
  const rows = largest
    .map((s, i) => {
      const y = 330 + i * 42;
      return `<line x1="${PAD}" x2="${PAD + 28}" y1="${y - 9}" y2="${y - 9}" stroke="${colour(colours.get(s.name)!)}" stroke-width="4" stroke-linecap="round"/>
      <text x="${PAD + 44}" y="${y}" font-family="${HEAD}" font-size="28" fill="${tokens.text}">${escape(s.name)}</text>
      <text x="560" y="${y}" font-family="${MONO}" font-size="24" fill="${tokens.ink}" text-anchor="end">${formatCount(s.cumulative.at(-1) ?? 0)}</text>`;
    })
    .join("");
  const max = Math.max(...data.sources.flatMap((s) => s.cumulative), 1);
  const lines = data.sources
    .map(
      (s) =>
        `<polyline points="${line(s.cumulative, 640, 200, 496, 290, max, true)}" fill="none" stroke="${colour(colours.get(s.name)!)}" stroke-width="2.5" stroke-linejoin="round"/>`,
    )
    .join("");
  const body = `
  <text x="${PAD}" y="232" font-family="${HEAD}" font-size="54" letter-spacing="-1.5" fill="${tokens.text}">Observing <tspan fill="${tokens.gold}">AI-assisted</tspan> research</text>
  ${rows}
  ${lines}
  <line x1="640" x2="1136" y1="490.5" y2="490.5" stroke="${tokens.ink}" stroke-opacity="0.2"/>`;
  const n = data.sources.length;
  return frame(
    `${n} PLATFORM${n === 1 ? "" : "S"} TRACKED`,
    `DATA UP TO ${shortDate(data.dates.at(-1)!)}`,
    body,
  );
}

/** Two columns of five fit the card; beyond that, the last row counts the rest. */
const SOURCES_SHOWN = 10;

export function sourcesCard(pages: SourcePage[], colours: Map<string, string>): string {
  const shown = pages.length > SOURCES_SHOWN ? pages.slice(0, SOURCES_SHOWN - 1) : pages;
  const perColumn = Math.ceil(Math.min(pages.length, SOURCES_SHOWN) / 2);
  const at = (i: number) => ({ x: i < perColumn ? PAD : 640, y: 300 + (i % perColumn) * 46 });
  const more = pages.length - shown.length;
  const rows =
    shown
      .map((p, i) => {
        const { x, y } = at(i);
        return `<line x1="${x}" x2="${x + 28}" y1="${y - 9}" y2="${y - 9}" stroke="${colour(colours.get(p.name) ?? "--ink")}" stroke-width="4" stroke-linecap="round"/>
      <text x="${x + 44}" y="${y}" font-family="${HEAD}" font-size="28" fill="${tokens.text}">${escape(p.name)}</text>
      <text x="${x + 496}" y="${y}" font-family="${MONO}" font-size="22" fill="${tokens.ink}" text-anchor="end">${formatCount(p.cumulative.at(-1) ?? 0)}</text>`;
      })
      .join("") +
    (more > 0
      ? `<text x="${at(shown.length).x + 44}" y="${at(shown.length).y}" font-family="${HEAD}" font-size="28" fill="${tokens.muted}">and ${more} more</text>`
      : "");
  const body = `
  <text x="${PAD}" y="232" font-family="${HEAD}" font-size="64" letter-spacing="-2" fill="${tokens.text}">Platforms</text>
  ${rows}`;
  const latest = pages.map((p) => p.snapshot).sort().at(-1)!;
  return frame(`${pages.length} PLATFORMS TRACKED`, `DATA UP TO ${shortDate(latest)}`, body);
}

/** A site colour as SVG attributes. The renderer does not know `color-mix`, so it is worked out here. */
function paint(css: string, attribute: "fill" | "stroke" = "fill"): string {
  const mix = css.match(/^color-mix\(in srgb, (var\([^)]+\)) (\d+)%, (transparent|var\([^)]+\))\)$/);
  if (!mix) return `${attribute}="${colour(css)}"`;
  const part = Number(mix[2]) / 100;
  if (mix[3] === "transparent") return `${attribute}="${colour(mix[1])}" ${attribute}-opacity="${part}"`;
  const rgb = (hex: string) => [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16));
  const [a, b] = [rgb(colour(mix[1])), rgb(colour(mix[3]))];
  return `${attribute}="#${a.map((v, i) => Math.round(v * part + b[i] * (1 - part)).toString(16).padStart(2, "0")).join("")}"`;
}

/** Text in the title font, which has no "ő": it is drawn as an "o" under two acute accents. The
 * offsets come from the widths of those letters (583 and 219 thousandths of the font size). */
function titleText(text: string, size: number, spacing = 0): string {
  const dx = (thousandths: number, less = 0) => ((thousandths * size) / 1000 - less).toFixed(2);
  const accents = `<tspan dx="${dx(-476, spacing)}">´</tspan><tspan dx="${dx(-69, spacing)}">´</tspan>`;
  return escape(text).replace(/ő(.)/g, (_, next) => `o${accents}<tspan dx="${dx(107)}">${next}</tspan>`);
}

/** An observation: its title and main number on the left, a small version of its figure on the right. */
function observationCard(title: string[], value: number, text: string[], until: string, figure: string): string {
  const lines = (parts: string[], y: number, step: number, size: number, spacing = 0) =>
    parts.map((t, i) => `<tspan x="${PAD}" y="${y + i * step}">${titleText(t, size, spacing)}</tspan>`).join("");
  const body = `
  <text font-family="${HEAD}" font-size="50" letter-spacing="-1.5" fill="${tokens.text}">${lines(title, 216, 56, 50, -1.5)}</text>
  <text x="${PAD - 2}" y="420" font-family="${HEAD}" font-weight="700" font-size="84" letter-spacing="-3" fill="${tokens.gold}">${formatCount(value)}</text>
  <text font-family="${HEAD}" font-size="26" fill="${tokens.ink}">${lines(text, 458, 32, 26)}</text>
  ${figure}`;
  return frame("OBSERVATIONS", `DATA UP TO ${shortDate(until)}`, body);
}
/** Where the figure goes: left, top, width and height. */
const FIGURE = { x: 516, y: 168, w: 620, h: 320 };

/** Squares in rows, as wide as the figure and in the middle of its height; none where `fill` is null. */
function squares(count: number, perRow: number, fill: (i: number) => string | null): string {
  const step = FIGURE.w / perRow;
  const top = FIGURE.y + (FIGURE.h - Math.ceil(count / perRow) * step) / 2;
  const size = (step * 0.84).toFixed(2);
  let out = "";
  for (let i = 0; i < count; i++) {
    const css = fill(i);
    const look = css ? paint(css) : `fill="${tokens.wash}"`;
    out += `<rect x="${(FIGURE.x + (i % perRow) * step).toFixed(2)}" y="${(top + Math.floor(i / perRow) * step).toFixed(2)}" width="${size}" height="${size}" rx="1.5" ${look}/>`;
  }
  return out;
}

export function erdosCard(board: Board): string {
  const on = new Map(board.problems.map((p) => [p[0], contributionsOn(p[2])]));
  const figure = squares(board.last, 50, (i) => {
    const n = on.get(i + 1);
    return n ? contributionColour(n) : null;
  });
  return observationCard(["The Erdős board"], board.problems.length, ["Erdős problems with", "AI-assisted work"], board.until, figure);
}

export function oeisCard(strip: Strip): string {
  const work = new Map(strip.blocks.map((b) => [b[0], b[1]]));
  const figure = squares(Math.floor(strip.last / strip.block) + 1, 32, (i) => {
    const n = work.get(i) ?? 0;
    return SEQUENCE_BINS.find(([from, to]) => n >= from && n <= to)?.[2] ?? null;
  });
  return observationCard(["OEIS sequences,", "by block"], strip.sequences, ["sequences with", "AI-assisted work"], strip.until, figure);
}

/** All that is on the map as the page opens, drawn in the map's own units. No number, unlike the
 * other observations: the map and its title take the room. */
export function skyCard(sky: Sky): string {
  const map = { x: W - PAD - 740, y: 137, w: 740, h: 370 };
  const dot = (l: number, b: number, r: number, look: string) => {
    const [x, y] = project(l, b);
    return `<circle cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="${r}" ${look}/>`;
  };
  const faint = `fill="none" stroke="${tokens.ink}" stroke-opacity="0.2"`;
  const objects = [...sky.objects].sort((a, b) => a[8].length - b[8].length);
  const figure = `<g transform="translate(${map.x + map.w / 2} ${map.y + map.h / 2}) scale(${(map.w / (4 * SKY_R)).toFixed(4)})">
    <path d="${skyOutline()}" fill="${tokens.paper}" stroke="${tokens.ink}" stroke-opacity="0.35"/>
    ${skyGrid().map((d) => `<path d="${d}" ${faint} stroke-width="0.6"/>`).join("")}
    ${sky.batch.map((b) => dot(b[2], b[3], 1.3, `${paint(categoryColour(sky.categories, b[5]))} opacity="0.6"`)).join("")}
    ${objects.map((o) => dot(o[3], o[4], skyRadius(o[8].length), paint(categoryColour(sky.categories, o[5])))).join("")}
    <path d="${eclipticLine()}" fill="none" stroke="${tokens.text}" stroke-width="1.6" stroke-dasharray="5 3" stroke-opacity="0.9"/>
  </g>`;
  const title = ["The sky of", "AI-assisted", "astronomy"]
    .map((t, i) => `<tspan x="${PAD}" y="${276 + i * 66}">${t}</tspan>`)
    .join("");
  const body = `<text font-family="${HEAD}" font-size="62" letter-spacing="-2" fill="${tokens.text}">${title}</text>
  ${figure}`;
  return frame("OBSERVATIONS", `DATA UP TO ${shortDate(sky.until)}`, body);
}

/** The lines by company, every platform together, as when the page opens. */
export function aiCard(data: AiWeeks): string {
  const colours = companyColours(data.companies);
  const n = Math.max(data.weeks.length - 1, 1);
  const x = (i: number) => (FIGURE.x + (i / n) * FIGURE.w).toFixed(1);
  const y = (share: number) => (FIGURE.y + FIGURE.h * (1 - share)).toFixed(1);
  let figure = [0, 0.25, 0.5, 0.75, 1]
    .map((s) => `<line x1="${FIGURE.x}" x2="${FIGURE.x + FIGURE.w}" y1="${y(s)}" y2="${y(s)}" stroke="${tokens.ink}" stroke-opacity="0.16"/>`)
    .join("");
  for (let c = data.companies.length - 1; c >= 0; c--) {
    // A week with too few names has no share: the line stops, and a week alone is a dot.
    const share = data.all.map(([, named, byCompany]) =>
      named >= data.min ? byCompany[c] / Math.max(1, byCompany.reduce((a, b) => a + b, 0)) : null,
    );
    let d = "";
    share.forEach((s, i) => {
      if (s === null) return;
      const before = (share[i - 1] ?? null) !== null;
      d += `${before ? "L" : "M"}${x(i)},${y(s)}`;
      if (!before && (share[i + 1] ?? null) === null) figure += `<circle cx="${x(i)}" cy="${y(s)}" r="4.5" ${paint(colours[c])}/>`;
    });
    figure += `<path d="${d}" fill="none" ${paint(colours[c], "stroke")} stroke-width="4" stroke-linejoin="round" stroke-linecap="round"/>`;
  }
  const named = data.all.reduce((sum, week) => sum + week[1], 0);
  return observationCard(["Which model,", "over time"], named, ["contributions", "name a model"], data.until, figure);
}

/** The weekly bars of the share naming an open-weight model, alone (full colour) or beside closed ones (pale). */
export function openWeightsCard(data: OpenWeights): string {
  // Numbers, as Figure 1 opens: one beside a closed model at the bottom, open-weight models only above.
  const top = Math.max(1, ...data.all.map(([, only, mixed]) => only + mixed));
  const band = FIGURE.w / Math.max(1, data.weeks.length);
  const y = (v: number) => FIGURE.y + FIGURE.h * (1 - v / top);
  let figure = `<line x1="${FIGURE.x}" x2="${FIGURE.x + FIGURE.w}" y1="${FIGURE.y + FIGURE.h}" y2="${FIGURE.y + FIGURE.h}" stroke="${tokens.ink}" stroke-opacity="0.3"/>`;
  data.all.forEach(([, only, mixed], i) => {
    const x = (FIGURE.x + band * i + band * 0.1).toFixed(1);
    const w = (band * 0.8).toFixed(1);
    const y1 = y(mixed);
    const y2 = y(mixed + only);
    figure += `<rect x="${x}" width="${w}" y="${y1.toFixed(1)}" height="${(FIGURE.y + FIGURE.h - y1).toFixed(1)}" ${paint("var(--rust)")}/>`;
    figure += `<rect x="${x}" width="${w}" y="${y2.toFixed(1)}" height="${(y1 - y2).toFixed(1)}" ${paint("var(--teal)")}/>`;
  });
  const [, only, mixed] = data.all.reduce((a, r) => a.map((v, j) => v + r[j]), [0, 0, 0]);
  return observationCard(["Open-weight", "models"], only + mixed, ["contributions name an", "open-weight model"], data.until, figure);
}

/** Submitters so far on each platform, as when the page opens. */
export function aiPairsCard(data: AiPairs): string {
  // The network as the page opens, smaller: the pairs named at least 100 times.
  const { colour } = companies(data);
  const { placed, links } = layout(data, 100, FIGURE.w, FIGURE.h, false);
  const strongest = data.links[0]?.[2] ?? 2;
  const log = (n: number) => Math.log(Math.max(1, n)) / Math.log(Math.max(2, strongest));
  const at = (p: { x: number; y: number }) => [(FIGURE.x + p.x).toFixed(1), (FIGURE.y + p.y).toFixed(1)];
  let figure = "";
  for (const [a, b, n] of [...links].sort((x, y) => x[2] - y[2])) {
    const [x1, y1] = at(a), [x2, y2] = at(b); // prettier-ignore
    figure += `<line x1="${x1}" y1="${y1}" x2="${x2}" y2="${y2}" ${paint(colour(a.node.company), "stroke")} stroke-width="${(0.6 + 6 * log(n)).toFixed(1)}" stroke-opacity="${(0.2 + 0.55 * log(n)).toFixed(2)}" stroke-linecap="round"/>`;
  }
  for (const p of placed) {
    const [x, y] = at(p);
    const c = colour(p.node.company);
    const r = p.r * 0.75;
    figure +=
      p.node.kind === "tool"
        ? `<circle cx="${x}" cy="${y}" r="${(r - 1.5).toFixed(1)}" fill="${tokens.card}" ${paint(c, "stroke")} stroke-width="${Math.max(2, r / 5).toFixed(1)}"/>`
        : `<circle cx="${x}" cy="${y}" r="${r.toFixed(1)}" ${paint(c)}/>`;
  }
  return observationCard(["Models and tools", "used together"], data.several, ["contributions name more", "than one model or tool"], data.until, figure);
}

/** The twelve largest areas as tiles, shaded as on the page, with their codes and numbers. */
export function areasCard(data: Areas, title: string[], text: string[]): string {
  const cols = 4, rows = 3, gap = 6; // prettier-ignore
  const w = (FIGURE.w - gap * (cols - 1)) / cols;
  const h = (FIGURE.h - gap * (rows - 1)) / rows;
  const largest = data.areas[0]?.[2] ?? 1;
  const tiles = data.areas.slice(0, cols * rows).map(([code, , count], i) => {
    const x = FIGURE.x + (i % cols) * (w + gap);
    const y = FIGURE.y + Math.floor(i / cols) * (h + gap);
    return `<rect x="${x.toFixed(1)}" y="${y.toFixed(1)}" width="${w.toFixed(1)}" height="${h.toFixed(1)}" rx="4" ${paint(`color-mix(in srgb, var(--teal) ${shade(count, largest)}%, transparent)`)}/>
    ${mono(x + 14, y + 32, code, tokens.text, "start", 18)}
    <text x="${(x + 14).toFixed(1)}" y="${(y + h - 18).toFixed(1)}" font-family="${MONO}" font-size="26" fill="${tokens.text}">${formatCount(count)}</text>`;
  });
  return observationCard(title, data.total, text, data.until, tiles.join(""));
}

export function submittersCard(platforms: Platform[], until: string): string {
  const first = platforms.map((p) => p.start).sort()[0] ?? addDays(until, -1);
  const days = Math.max(1, daysBetween(first, until));
  const top = Math.log10(Math.max(10, ...platforms.map((p) => p.counts.at(-1)!)) * 1.25);
  const y = (n: number) => (FIGURE.y + FIGURE.h * (1 - Math.log10(Math.max(1, n)) / top)).toFixed(1);
  const grid = [1, 10, 100, 1000, 10000, 100000]
    .filter((n) => Math.log10(n) <= top)
    .map((n) => `<line x1="${FIGURE.x}" x2="${FIGURE.x + FIGURE.w}" y1="${y(n)}" y2="${y(n)}" stroke="${tokens.ink}" stroke-opacity="0.16"/>`);
  const lines = platforms.map(({ start, counts, colour: css }) => {
    const x = (i: number) => (FIGURE.x + ((daysBetween(first, start) + i) / days) * FIGURE.w).toFixed(1);
    return `<polyline points="${counts.map((n, i) => `${x(i)},${y(n)}`).join(" ")}" fill="none" ${paint(css, "stroke")} stroke-width="4" stroke-linejoin="round" stroke-linecap="round"/>`;
  });
  return observationCard(["Submitters", "over time"], platforms.length, ["platforms whose", "submitters we can count"], until, [...grid, ...lines.reverse()].join(""));
}

/** The Control Room's list page (spec.md §8.5): its name and line, and no data. */
export function returningCard(platforms: ActivePlatform[], snapshot: string): string {
  const shares = platforms.map((p) => p.returns.map((r) => r.back / r.of));
  const top = Math.max(0.1, ...shares.flat()) * 1.05;
  const steps = Math.max(2, ...shares.map((s) => s.length));
  const x = (k: number) => (FIGURE.x + (FIGURE.w * (k + 0.5)) / steps).toFixed(1);
  const y = (share: number) => (FIGURE.y + FIGURE.h * (1 - share / top)).toFixed(1);
  const grid = [0, 0.2, 0.4, 0.6, 0.8, 1]
    .filter((v) => v <= top)
    .map((v) => `<line x1="${FIGURE.x}" x2="${FIGURE.x + FIGURE.w}" y1="${y(v)}" y2="${y(v)}" stroke="${tokens.ink}" stroke-opacity="0.16"/>`);
  const lines = platforms.map(
    (p, i) =>
      `<polyline points="${shares[i].map((s, k) => `${x(k)},${y(s)}`).join(" ")}" fill="none" ${paint(p.colour, "stroke")} stroke-width="4" stroke-linejoin="round" stroke-linecap="round"/>` +
      shares[i].map((s, k) => `<circle cx="${x(k)}" cy="${y(s)}" r="6" ${paint(p.colour)}/>`).join(""),
  );
  const until = platforms.map((p) => p.until).sort()[0] ?? snapshot;
  return observationCard(["Do submitters", "come back?"], platforms.length, ["platforms", "compared"], until, [...grid, ...lines.reverse()].join(""));
}

export function controlRoomCard(): string {
  const body = `
  <text x="${PAD - 4}" y="318" font-family="${HEAD}" font-size="112" letter-spacing="-4" fill="${tokens.text}">The Control Room</text>
  <text font-family="${HEAD}" font-size="34" fill="${tokens.ink}"><tspan x="${PAD}" y="392">Short notes on what we see in the data,</tspan><tspan x="${PAD}" y="436">written by a person.</tspan></text>`;
  return frame("", "NOTES FROM THE OBSERVER", body, false);
}

/** One note (spec.md §8.5): its title, as large as it fits, between the name and its date. */
export function noteCard(title: string, date: string): string {
  const { size, lines } = cardTitle(title);
  const step = Math.round(size * 1.12);
  // The lines sit in the middle of the room between the wordmark and the footer's rule.
  const [top, bottom] = [150, H - 120];
  const first = Math.round((top + bottom) / 2 - ((lines.length - 1) * step) / 2 + size * 0.35);
  const tspans = lines.map((line, i) => `<tspan x="${PAD - 2}" y="${first + i * step}">${escape(line)}</tspan>`).join("");
  const { day, time } = stamp(date);
  const body = `
  <text font-family="${HEAD}" font-size="${size}" letter-spacing="${(-size * 0.03).toFixed(1)}" fill="${tokens.text}">${tspans}</text>`;
  return frame("THE CONTROL ROOM", `${day.toUpperCase()} · ${time}`, body, false);
}

export function toPng(svg: string): Buffer {
  return new Resvg(svg, {
    fitTo: { mode: "width", value: W },
    font: { fontFiles: FONT_FILES, loadSystemFonts: false, defaultFontFamily: HEAD },
  })
    .render()
    .asPng();
}
