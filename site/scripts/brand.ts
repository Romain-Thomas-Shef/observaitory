/**
 * Draws the logo for anyone who needs it outside the site: the planet alone, and the planet with
 * the name, as in the header; and a 3:1 banner for profiles on social networks, with the front
 * page's title and the site's address. Each comes in the dark and the light theme, on
 * that theme's page colour, as SVG (letters turned into shapes, so no font is needed) and as PNG. The drawing comes
 * from `Logo.astro` and the colours from `tokens.css`, so there is one of each.
 *
 * Run with `npm run brand`. The logos go to `public/brand/`, served with the site; the banners go to
 * `docs/brand/` at the top of the repository, kept there but not served (spec.md §8.2.1). Run it
 * again if the logo changes.
 */
import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { Resvg } from "@resvg/resvg-js";

const read = (path: string) => readFileSync(new URL(`../${path}`, import.meta.url), "utf8");

// The tokens of each theme: the dark theme is the first block of tokens.css; the light theme's
// block changes some of them.
const css = read("src/styles/tokens.css");
const block = (text: string) => Object.fromEntries([...text.matchAll(/--([\w-]+):\s*([^;]+);/g)].map((m) => [m[1], m[2].trim()]));
const lightBlock = css.match(/:root\[data-theme="light"\]\s*\{([^}]*)\}/)?.[1];
if (!lightBlock) throw new Error("No light theme found in tokens.css");
const dark = block(css.split("}")[0]);
const themes = { dark, light: { ...dark, ...block(lightBlock) } };

const shape = read("src/components/Logo.astro").match(/<svg[^>]*>([\s\S]*?)<\/svg>/)?.[1];
if (!shape) throw new Error("No drawing found in Logo.astro");
const fonts = ["Quattrocento-Regular.ttf", "Quattrocento-Bold.ttf", "JetBrainsMono.ttf"].map((f) => new URL(`../src/og/fonts/${f}`, import.meta.url).pathname);
const render = (svg: string) => new Resvg(svg, { font: { fontFiles: fonts, loadSystemFonts: false, defaultFontFamily: "Quattrocento" } });
const bare = (w: number, h: number, body: string) => `<svg xmlns="http://www.w3.org/2000/svg" width="${w}" height="${h}">${body}</svg>`;

// The header's proportions (Header.astro, Brand.astro): a 30px logo, a 10px gap, then the name in
// bold Quattrocento at 1.35rem (21.6px), tracked -0.01em, with "AI" in the accent colour. Here
// eight times larger, with a margin of a third of the logo all round.
const k = 8;
const [size, gap, font, margin] = [30 * k, 10 * k, 21.6 * k, 10 * k];
// The planet alone goes in a 512px square, its drawn outline centred and 384px across at most.
const S = 512;
// The banner: 3:1 like Bluesky's, drawn on 1500×500 and saved as 3000×1000. Its text is centred,
// across and down (Bluesky shows a strip from the middle), so a narrow view keeps it, and stays
// above the bottom left, which the profile picture covers.
const [BW, BH] = [1500, 500];

const out = new URL("../public/brand/", import.meta.url);
const kept = new URL("../../docs/brand/", import.meta.url);
for (const dir of [out, kept]) mkdirSync(dir, { recursive: true });

for (const [theme, raw] of Object.entries(themes)) {
  const token = (name: string): string => {
    const ref = raw[name].match(/^var\(--([\w-]+)\)$/);
    return ref ? token(ref[1]) : raw[name];
  };
  const planet = shape.replace('class="planet"', `fill="${token("ink")}"`).replace('class="ring"', `stroke="${token("gold")}"`);
  const logo = (x: number, y: number, s: number) => `<g transform="translate(${x} ${y}) scale(${s / 24})">${planet}</g>`;
  const name = (x: number, y: number) =>
    `<text x="${x}" y="${y}" font-family="Quattrocento" font-weight="700" font-size="${font}" letter-spacing="${-0.01 * font}" fill="${token("ink")}">The observ<tspan fill="${token("accent")}">AI</tspan>tory</text>`;
  const svg = (w: number, h: number, body: string) =>
    `<svg xmlns="http://www.w3.org/2000/svg" width="${w}" height="${h}" viewBox="0 0 ${w} ${h}"><rect width="${w}" height="${h}" fill="${token("paper")}"/>${body}</svg>`;

  // The width of the name, from a first drawing of it alone, without the background.
  const box = render(bare(4000, 400, name(0, 300))).getBBox();
  if (!box) throw new Error("The name was not drawn: are the fonts there?");
  const width = Math.ceil(margin + size + gap + box.width + margin);
  // The name's baseline, so that its capitals (from the baseline at 300 up to the box's top) sit
  // centred on the logo, as in the header.
  const baseline = margin + size / 2 + (300 - box.y) / 2;

  const drawn = render(bare(24, 24, logo(0, 0, 24))).getBBox();
  if (!drawn) throw new Error("The logo was not drawn");
  const scale = 384 / Math.max(drawn.width, drawn.height);
  const [lx, ly] = [S / 2 - (drawn.x + drawn.width / 2) * scale, S / 2 - (drawn.y + drawn.height / 2) * scale];

  const banner = svg(
    BW,
    BH,
    `<text x="${BW / 2}" y="216" font-family="Quattrocento" font-size="84" letter-spacing="-2.5" fill="${token("text")}" text-anchor="middle">Observing <tspan fill="${token("accent")}">AI-assisted</tspan> research</text>
    <text x="${BW / 2}" y="282" font-family="Quattrocento" font-size="34" fill="${token("ink")}" text-anchor="middle">A daily record of what is posted, and where.</text>
    <text x="${BW / 2}" y="342" font-family="JetBrains Mono" font-size="20" letter-spacing="2" fill="${token("muted")}" text-anchor="middle">OBSERVAITORY.ORG</text>`,
  );

  const images = {
    [`observaitory-logo-${theme}`]: render(svg(S, S, logo(lx, ly, 24 * scale))),
    [`observaitory-logo-name-${theme}`]: render(svg(width, size + 2 * margin, logo(margin, margin, size) + name(margin + size + gap - box.x, baseline))),
    [`observaitory-banner-${theme}`]: new Resvg(banner, {
      fitTo: { mode: "width", value: 2 * BW },
      font: { fontFiles: fonts, loadSystemFonts: false, defaultFontFamily: "Quattrocento" },
    }),
  };
  for (const [file, image] of Object.entries(images)) {
    const [dir, shown] = file.includes("banner") ? [kept, "docs/brand"] : [out, "site/public/brand"];
    writeFileSync(new URL(`${file}.svg`, dir), image.toString());
    writeFileSync(new URL(`${file}.png`, dir), image.render().asPng());
    console.log(`${shown}/${file}.svg, .png`);
  }
}
