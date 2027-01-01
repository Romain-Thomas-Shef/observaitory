/**
 * Moves positions apart until each is at least `gap` from the next, as little as possible, keeping
 * their order and staying up to `max`. Positions are given and returned in increasing order.
 */
export function spread(positions: number[], gap: number, max: number): number[] {
  const placed: number[] = [];
  for (const x of positions) placed.push(Math.max(x, (placed.at(-1) ?? -Infinity) + gap));
  let limit = max;
  for (let i = placed.length - 1; i >= 0; i--) {
    placed[i] = Math.min(placed[i], limit);
    limit = placed[i] - gap;
  }
  return placed;
}
