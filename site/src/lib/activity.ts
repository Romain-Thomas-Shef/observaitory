/** The numbers of "Do submitters come back?" (spec.md §7.2, §8.4). Runs in the browser and at build time. */

export interface Activity {
  /** The last full day counted. */
  until: string;
  /** For each step of days after the first one: who posted again in it, of those measured. */
  returns: { from: number; to: number; back: number; of: number }[];
  /** Submitters by their number of contributions; the last group has no end. */
  groups: { from: number; to: number | null; submitters: number; contributions: number }[];
}
export interface ActivePlatform extends Activity {
  key: string;
  name: string;
  colour: string;
}

const count = (n: number) => n.toLocaleString("en-GB");

/** "53%", "0.7%", "0%" */
export function formatShare(part: number, whole: number): string {
  const percent = whole ? (100 * part) / whole : 0;
  return `${percent > 0 && percent < 0.95 ? percent.toFixed(1) : Math.round(percent)}%`;
}

/** "once", "2 to 5 times", "21 times or more" */
export const times = ({ from, to }: { from: number; to: number | null }): string =>
  to === null ? `${from} times or more` : from === to ? (from === 1 ? "once" : `${from} times`) : `${from} to ${to} times`;

export const totals = (groups: Activity["groups"]) => ({
  submitters: groups.reduce((sum, g) => sum + g.submitters, 0),
  contributions: groups.reduce((sum, g) => sum + g.contributions, 0),
});

const people = (n: number) => `${count(n)} ${n === 1 ? "submitter" : "submitters"}`;

/** What a group's blocks say, the same in both bars: how many submitters, and what they made. */
export function groupText(platform: Pick<ActivePlatform, "name" | "groups">, i: number): string {
  const group = platform.groups[i];
  const all = totals(platform.groups);
  const made = `${count(group.contributions)} ${group.contributions === 1 ? "contribution" : "contributions"}`;
  return (
    `${people(group.submitters)} (${formatShare(group.submitters, all.submitters)}) posted ${times(group)}, ` +
    `making ${made}: ${formatShare(group.contributions, all.contributions)} of all on ${platform.name}.`
  );
}

/** The line under a platform's bars: its most active group. */
export function summaryText({ groups }: Pick<Activity, "groups">): string {
  const all = totals(groups);
  const most = groups.at(-1)!;
  return `${formatShare(most.submitters, all.submitters)} of submitters made ${formatShare(most.contributions, all.contributions)} of the contributions.`;
}
