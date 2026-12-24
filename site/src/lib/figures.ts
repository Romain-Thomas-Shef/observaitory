/**
 * Colours and drawing shared by the observations (spec.md §8.4) and their preview images (§8.2.1),
 * so that an image always looks like its page. Runs in the browser and at build time.
 */

const COMPANY: Record<string, string> = {
  Anthropic: "var(--rust)",
  OpenAI: "var(--teal)",
  Google: "var(--sky)",
  DeepSeek: "var(--lavender)",
  xAI: "var(--sage)",
  Harmonic: "var(--gold)",
};
const SPARE = ["var(--rose)", "var(--gold)", "var(--sage)", "var(--lavender)", "var(--ink)"];

/** A colour for each company, in order; the last one is "Other companies", in a quiet colour. */
export function companyColours(companies: string[]): string[] {
  let spare = 0;
  return companies.map((c, k) => (k === companies.length - 1 ? "var(--muted)" : (COMPANY[c] ?? SPARE[spare++ % SPARE.length])));
}

/** The Erdős board: by the number of platforms with work on a problem, the last for 4 or more. */
export const PLATFORM_COUNTS = [
  "",
  "color-mix(in srgb, var(--ink) 33%, transparent)",
  "var(--teal)",
  "var(--gold)",
  "var(--rust)",
];

/** From, to, colour. One colour for each range, so neighbouring ranges stay apart. */
export type Bin = [number, number, string];
/** The Erdős board: by the number of contributions on a problem, steps included. */
export const CONTRIBUTION_BINS: Bin[] = [
  [1, 1, "color-mix(in srgb, var(--ink) 33%, transparent)"],
  [2, 5, "var(--sky)"],
  [6, 20, "var(--teal)"],
  [21, 100, "var(--gold)"],
  [101, Infinity, "var(--rust)"],
];
/** The contributions on a problem, from `[source, contributions, follow-ups]` of each platform. */
export const contributionsOn = (counts: [number, number, number][]): number => counts.reduce((sum, [, n]) => sum + n, 0);
export const contributionColour = (n: number): string => CONTRIBUTION_BINS.find(([from, to]) => n >= from && n <= to)![2];
/** The OEIS blocks: by the number of sequences with work. */
export const SEQUENCE_BINS: Bin[] = [
  [1, 10, "color-mix(in srgb, var(--lavender) 45%, transparent)"],
  [11, 25, "var(--lavender)"],
  [26, 50, "var(--sky)"],
  [51, 100, "var(--teal)"],
  [101, 150, "var(--sage)"],
  [151, Infinity, "var(--gold)"],
];

/** The sky map's colours are tied to names, so they stay the same when the data changes. */
const CATEGORY: Record<string, string> = {
  "Compact objects": "var(--teal)",
  Exoplanets: "var(--lavender)",
  "Stars and transients": "var(--sage)",
  Extragalactic: "var(--gold)",
};
const CATEGORY_SPARE = ["var(--rose)", "var(--sky)", "var(--rust)"];
const CATALOGUE: Record<string, string> = {
  Gaia: "var(--ink)",
  TIC: "var(--gold)",
  TOI: "var(--rust)",
  Roman: "var(--lavender)",
  TYC: "var(--rose)",
  WISE: "var(--sky)",
  "AT / SN": "var(--sage)",
  HD: "var(--teal)",
};
/** A name's own colour; a name without one takes, in alphabetical order, one that no name shown has. */
function named(names: string[], i: number, own: Record<string, string>, spare: string[] = []): string {
  if (own[names[i]]) return own[names[i]];
  const free = [...Object.values(own), ...spare].filter((c) => !names.some((n) => own[n] === c));
  const others = names.filter((n) => !own[n] && n !== "None" && n !== "Other").sort();
  return (free.length ? free : Object.values(own))[others.indexOf(names[i]) % (free.length || Object.keys(own).length)];
}
export const SKY_NONE = "color-mix(in srgb, var(--muted) 55%, var(--text))";
export const categoryColour = (categories: string[], i: number): string =>
  categories[i] === "None" ? SKY_NONE : named(categories, i, CATEGORY, CATEGORY_SPARE);
export const catalogueColour = (catalogues: string[], i: number): string =>
  catalogues[i] === "None" ? SKY_NONE : catalogues[i] === "Other" ? "var(--muted)" : named(catalogues, i, CATALOGUE);

/** The radius of an object on the sky map, from its number of contributions, follow-ups included. */
export const skyRadius = (contributions: number): number => (contributions >= 4 ? 3.6 : contributions >= 2 ? 2.9 : 2.3);

const D = Math.PI / 180;
/** Half the height of the map; its half width is twice that. */
export const SKY_R = 100 * Math.SQRT2;
/** Mollweide, longitude increasing to the left, centred on 0. Degrees in, map units out. */
export function project(lon: number, lat: number): [number, number] {
  const l = ((((lon + 180) % 360) + 360) % 360) - 180;
  const phi = lat * D;
  let t = phi;
  for (let i = 0; i < 30; i++) {
    const f = (2 * t + Math.sin(2 * t) - Math.PI * Math.sin(phi)) / (2 + 2 * Math.cos(2 * t));
    t -= f;
    if (Math.abs(f) < 1e-9) break;
  }
  if (Math.abs(phi) > Math.PI / 2 - 1e-9) t = Math.sign(phi) * (Math.PI / 2);
  return [-((2 * SKY_R) / Math.PI) * l * D * Math.cos(t), -SKY_R * Math.sin(t)];
}

/** From equatorial to galactic coordinates. */
const G = [
  [-0.0548755604162154, -0.873437090234885, -0.4838350155487132],
  [0.4941094278755837, -0.4448296299600112, 0.7469822444972189],
  [-0.8676661490190047, -0.1980763734312015, 0.4559837761750669],
];
type V = [number, number, number];
const vec = (lon: number, lat: number): V => [Math.cos(lat * D) * Math.cos(lon * D), Math.cos(lat * D) * Math.sin(lon * D), Math.sin(lat * D)];
const angles = (v: V): [number, number] => [(((Math.atan2(v[1], v[0]) / D) % 360) + 360) % 360, Math.asin(Math.max(-1, Math.min(1, v[2]))) / D];
const times = (v: V): V => [0, 1, 2].map((i) => [0, 1, 2].reduce((a, j) => a + G[i][j] * v[j], 0)) as V;
const toGalactic = (ra: number, dec: number) => angles(times(vec(ra, dec)));
const tilt = 23.4392911 * D;
const ecliptic = (lam: number) => angles([Math.cos(lam * D), Math.cos(tilt) * Math.sin(lam * D), Math.sin(tilt) * Math.sin(lam * D)]);
/** A line through the points, broken where it wraps round the edge. */
function path(points: [number, number][]): string {
  let d = "";
  let prev: [number, number] | null = null;
  for (const [lon, lat] of points) {
    const p = project(lon, lat);
    d += `${prev && Math.abs(p[0] - prev[0]) < SKY_R ? "L" : "M"}${p[0].toFixed(2)},${p[1].toFixed(2)}`;
    prev = p;
  }
  return d;
}

const steps = [...Array(361).keys()];
/** The edge of the map. */
export const skyOutline = (): string =>
  `${path([...steps.map((i): [number, number] => [180 - 1e-6, i / 2 - 90]), ...steps.map((i): [number, number] => [-180 + 1e-6, 90 - i / 2])])}Z`;
/** Lines every 60° of longitude and 30° of latitude. */
export const skyGrid = (): string[] => [
  ...[-120, -60, 0, 60, 120].map((lon) => path(steps.map((i) => [lon, i / 2 - 90]))),
  ...[-60, -30, 0, 30, 60].map((lat) => path(steps.map((i) => [i - 180, lat]))),
];
/** The plane of the Solar System. */
export const eclipticLine = (): string =>
  path(steps.map((i) => toGalactic(...ecliptic(i))).sort((a, b) => ((a[0] + 180) % 360) - ((b[0] + 180) % 360)));
