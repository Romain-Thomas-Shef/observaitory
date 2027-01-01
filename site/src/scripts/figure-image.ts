/**
 * Saves a figure as an image, as it is on the screen: its range, scale, lines and colours
 * (spec.md §8.2.6). The figure is copied into an SVG image with the page's styles and fonts, which
 * the browser then draws on a canvas. Nothing is sent anywhere.
 */
import { fileName, fontFiles, holds, imageScale } from "../lib/figureimage";

const PAD = 28;
/** Parts that only make sense on the page. */
const LEFT_OUT = ".controls, .zoom, .onpage, #onpage, [role='tooltip'], script, noscript, .embed-open, .embed-panel, .image-save, .switch[aria-pressed='false'], .key li:has([aria-pressed='false']), [hidden]";

const asDataUrl = (blob: Blob) =>
  new Promise<string>((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(reader.result as string);
    reader.onerror = () => reject(reader.error);
    reader.readAsDataURL(blob);
  });

const get = (url: string) => fetch(url).then((r) => (r.ok ? r : Promise.reject(new Error(`${r.status} ${url}`))));

/** The fonts the text needs, inside the styles, as an image cannot load files. Without them, the image uses the reader's own. */
async function fonts(text: string): Promise<string> {
  const link = document.querySelector<HTMLLinkElement>('link[rel="stylesheet"][href^="https://fonts.googleapis.com"]');
  if (!link) return "";
  try {
    const files = fontFiles(await get(link.href).then((r) => r.text())).filter((f) => holds(f, text));
    const data = new Map<string, Promise<string>>();
    for (const { url } of files) if (!data.has(url)) data.set(url, get(url).then((r) => r.blob()).then(asDataUrl));
    return (await Promise.all(files.map(async ({ css, url }) => css.replace(url, await data.get(url)!)))).join("\n");
  } catch {
    return "";
  }
}

/** The page's own styles. Those of another website cannot be read, and are only fonts. */
function styles(): string {
  return [...document.styleSheets]
    .flatMap((sheet) => {
      try {
        return [...sheet.cssRules].map((rule) => rule.cssText);
      } catch {
        return [];
      }
    })
    .join("\n");
}

function element(tag: string, style: string, ...children: (Node | string)[]): HTMLElement {
  const made = document.createElement(tag);
  made.style.cssText = style;
  made.append(...children);
  return made;
}

/** What the reader chose above the figure, such as "Colour by: Month of earliest work". */
function choices(figure: HTMLElement): string {
  return [...figure.querySelectorAll<HTMLElement>(".controls [role='group'], .controls[role='group']")]
    .flatMap((group) => {
      const label = group.querySelector(":scope > span")?.textContent?.trim();
      const chosen = group.querySelector(":scope > button[aria-pressed='true']")?.textContent?.trim();
      return label && chosen ? [`${label}: ${chosen}`] : [];
    })
    .join(" · ");
}

/** The figure between its title and its source, without what only makes sense on the page. */
function sheet(figure: HTMLElement, title: string, day: string, width: number): HTMLElement {
  const copy = figure.cloneNode(true) as HTMLElement;
  copy.style.margin = "16px 0 0";
  const caption = copy.querySelector("figcaption")!;
  // The numbered events belong to the chart while it shows them.
  const events = figure.parentElement!.querySelector<HTMLElement>(":scope > #events-box, :scope > #events");
  if (figure.querySelector("#events-switch") && events && !events.hidden) caption.before(events.cloneNode(true));
  copy.querySelector<HTMLElement>(".fig")!.style.paddingBottom = "20px"; // no icon in the image
  const chosen = choices(figure);
  if (chosen) copy.querySelector(".fig")!.prepend(element("p", "margin-bottom: 10px; font: 0.95rem var(--f-ui); color: var(--muted)", chosen));
  copy.querySelectorAll(LEFT_OUT).forEach((part) => part.remove());
  const logo = document.querySelector("header .home svg")?.cloneNode(true) as SVGElement | undefined;
  logo?.style.setProperty("flex", "none");
  const address = element("span", "margin-left: auto; font: 0.95rem var(--f-ui); color: var(--ink)", `${day} · observaitory.org${location.pathname.replace(/\/$/, "")}`);
  const source = element("div", "display: flex; flex-wrap: wrap; align-items: center; gap: 4px 8px; margin-top: 14px; padding-top: 12px; border-top: 1px solid var(--rule)");
  source.append(...(logo ? [logo] : []), element("span", "font: 1.05rem var(--f-head); color: var(--heading); white-space: nowrap", "The observAItory"), address);
  const body = element("body", `width: ${width + 2 * PAD}px; padding: ${PAD}px; background: var(--paper)`);
  body.append(element("h2", "font-size: 1.9rem", title), copy, source);
  return body;
}

/** The height of the sheet, measured on the page, out of sight. */
function measure(body: HTMLElement): number {
  const box = element("div", `position: absolute; left: -99999px; top: 0; font: 18px/1.65 var(--f-body)`);
  const inner = element("div", body.style.cssText);
  inner.append(...[...body.childNodes].map((n) => n.cloneNode(true)));
  box.append(inner);
  box.inert = true;
  document.body.append(box);
  const height = Math.ceil(inner.getBoundingClientRect().height);
  box.remove();
  return height;
}

export async function figureImage(figure: HTMLElement, title: string, day: string): Promise<Blob> {
  const width = Math.round(figure.getBoundingClientRect().width);
  const body = sheet(figure, title, day, width);
  const [w, h] = [width + 2 * PAD, measure(body)];
  const css = `${await fonts(body.textContent!)}\n${styles()}`;
  const SVG = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(SVG, "svg");
  svg.setAttribute("width", String(w));
  svg.setAttribute("height", String(h));
  // The image's root takes the page's theme, so the colours are those on the screen.
  const { theme } = document.documentElement.dataset;
  if (theme) svg.dataset.theme = theme;
  const style = document.createElementNS(SVG, "style");
  style.textContent = css;
  const holder = document.createElementNS(SVG, "foreignObject");
  holder.setAttribute("width", "100%");
  holder.setAttribute("height", "100%");
  holder.append(body);
  svg.append(style, holder);

  const image = new Image();
  image.src = `data:image/svg+xml;charset=utf-8,${encodeURIComponent(new XMLSerializer().serializeToString(svg))}`;
  await image.decode();
  const scale = imageScale(w, h);
  const canvas = document.createElement("canvas");
  canvas.width = Math.floor(w * scale);
  canvas.height = Math.floor(h * scale);
  const context = canvas.getContext("2d")!;
  // Safari draws the first time before the fonts are ready.
  context.drawImage(image, 0, 0, canvas.width, canvas.height);
  await new Promise((done) => setTimeout(done, 100));
  context.clearRect(0, 0, canvas.width, canvas.height);
  context.drawImage(image, 0, 0, canvas.width, canvas.height);
  return new Promise((resolve, reject) => canvas.toBlob((b) => (b ? resolve(b) : reject(new Error("No image"))), "image/png"));
}

for (const button of document.querySelectorAll<HTMLButtonElement>(".image-save")) {
  button.addEventListener("click", async () => {
    const figure = button.closest("figure")!;
    const message = button.querySelector("span")!;
    button.disabled = true;
    try {
      const title = button.dataset.title || document.querySelector("h1")!.textContent!.trim();
      const url = URL.createObjectURL(await figureImage(figure, title, button.dataset.date!));
      const several = document.querySelectorAll("figure[data-number]").length > 1;
      const link = document.createElement("a");
      link.href = url;
      link.download = fileName(location.pathname, several ? figure.dataset.number : undefined, button.dataset.day!);
      link.click();
      setTimeout(() => URL.revokeObjectURL(url), 60_000);
    } catch {
      message.textContent = "The image could not be made";
      setTimeout(() => (message.textContent = ""), 4000);
    }
    button.disabled = false;
  });
}
