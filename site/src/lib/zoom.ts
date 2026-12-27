/** Zooming and moving in the sky map (spec.md §8.4). Pure functions, used in the browser. */

/** The part of the map in view: its centre, in map units, and how many times it is enlarged. */
export interface Window {
  x: number;
  y: number;
  k: number;
}

/** The whole map, centred on 0, in map units. */
export const WIDTH = 584;
export const HEIGHT = 302;
/** Enough to tell apart the stars of a field a degree or two wide. */
export const MOST = 40;
export const WHOLE: Window = { x: 0, y: 0, k: 1 };

/** The nearest window that shows nothing beyond the map. */
export function within({ x, y, k }: Window): Window {
  const zoom = Math.min(MOST, Math.max(1, k));
  const keep = (v: number, size: number) => {
    const most = (size / 2) * (1 - 1 / zoom);
    return Math.min(most, Math.max(-most, v)) || 0;
  };
  return { x: keep(x, WIDTH), y: keep(y, HEIGHT), k: zoom };
}

/** Enlarge by a factor, the given point of the map staying where it is on the screen. */
export function zoomAt(w: Window, factor: number, [px, py]: [number, number] = [w.x, w.y]): Window {
  const k = Math.min(MOST, Math.max(1, w.k * factor));
  return within({ x: px + ((w.x - px) * w.k) / k, y: py + ((w.y - py) * w.k) / k, k });
}

export const viewBox = ({ x, y, k }: Window): string =>
  [x - WIDTH / 2 / k, y - HEIGHT / 2 / k, WIDTH / k, HEIGHT / k].map((v) => +v.toFixed(3)).join(" ");

/** Whether a point of the map is in view, not right at the edge. */
export const inView = (w: Window, [x, y]: [number, number]): boolean =>
  Math.abs(x - w.x) < (0.47 * WIDTH) / w.k && Math.abs(y - w.y) < (0.47 * HEIGHT) / w.k;

/** The size of a point in map units: on the screen it grows much less than the map, so that a crowded field opens up. */
export const pointSize = (r: number, k: number): number => r / k ** 0.75;
