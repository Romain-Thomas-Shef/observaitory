/** The sky map's views (spec.md §8.4). Pure functions, used in the browser. */
import type { Sky } from "./sky";

export type SkyView = "all" | "more" | "latest";
type Data = Pick<Sky, "objects" | "batch" | "rows">;

/** The objects and batch objects of a view, as indices, in the order they are listed. */
export interface Selection {
  objects: number[];
  batch: number[];
  /** The day of the latest additions. */
  day?: string;
}

/** The field of an observing programme, such as "Roman WFI program 1049": a place, not an object. */
const PROGRAMME = /^Roman (?:WFI )?(?:programs?|PID) [\d, ]+$/i;

const newest = (data: Data, i: number) => data.rows[data.objects[i][8][0]][3];
/** The day an object came onto the map: that of its first contribution. */
const added = (data: Data, i: number) =>
  data.objects[i][8].reduce((day, k) => (data.rows[k][3] < day ? data.rows[k][3] : day), newest(data, i));

export function select(data: Data, view: SkyView): Selection {
  const objects = data.objects.map((_, i) => i);
  const batch = data.batch.map((_, i) => i);
  if (view === "all") return { objects, batch };
  const listed = (a: number, b: number) =>
    data.objects[b][7] - data.objects[a][7] || data.objects[b][8].length - data.objects[a][8].length || newest(data, b).localeCompare(newest(data, a)) || a - b;
  if (view === "more") return { objects: objects.filter((i) => data.objects[i][8].length > 1 && !PROGRAMME.test(data.objects[i][0] ?? "")).sort(listed), batch: [] };
  const days = objects.map((i) => added(data, i));
  const day = days.reduce((last, d) => (d > last ? d : last), "");
  return {
    objects: objects.filter((i) => days[i] === day).sort(listed),
    batch: batch.filter((i) => data.rows[data.batch[i][4]][3] === day),
    day,
  };
}

/** A group chosen in the legend: a category or catalogue (its index), or the objects from lists. */
export type Group = number | "lists";

/** The part of a selection that is in a group. */
export function narrow(data: Data, selection: Selection, by: "category" | "catalogue", group: Group | null): Selection {
  if (group === null) return selection;
  if (group === "lists") return { ...selection, objects: [] };
  const at = by === "category" ? 5 : 6; // the same places in both kinds of object
  return {
    ...selection,
    objects: selection.objects.filter((i) => data.objects[i][at] === group),
    batch: selection.batch.filter((i) => data.batch[i][at] === group),
  };
}

/** How many points of a selection each category or catalogue has, both kinds of points together. */
export function counts(data: Data, selection: Selection, by: "category" | "catalogue"): Map<number, number> {
  const at = by === "category" ? 5 : 6;
  const count = new Map<number, number>();
  const points = [...selection.objects.map((i) => data.objects[i][at]), ...selection.batch.map((i) => data.batch[i][at])];
  for (const kind of points) count.set(kind, (count.get(kind) ?? 0) + 1);
  return count;
}

/** The contributions these batch objects come from, as [row, number of objects], longest list first. */
export function lists(data: Data, batch: number[]): [number, number][] {
  const count = new Map<number, number>();
  for (const i of batch) count.set(data.batch[i][4], (count.get(data.batch[i][4]) ?? 0) + 1);
  return [...count].sort((a, b) => b[1] - a[1] || a[0] - b[0]);
}
