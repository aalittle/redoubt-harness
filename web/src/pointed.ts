// Which point of a chart a person is on. No React here, so tests/test_pointed.py can run it as it is.

/** The point nearest to a place across the drawing, from 0 at its left edge to 1 at its right. */
export const nearest = (across: number, count: number) =>
  Math.min(count - 1, Math.max(0, Math.round(across * (count - 1))));

/** The same where each point has a column of its own, so that all of the column counts. */
export const inside = (across: number, count: number) =>
  Math.min(count - 1, Math.max(0, Math.floor(across * count)));

/** Where a key moves to, as on any slider, or null for a key that isn't the chart's. */
export function moved(key: string, at: number, count: number): number | null {
  const to = {
    ArrowLeft: at - 1,
    ArrowDown: at - 1,
    ArrowRight: at + 1,
    ArrowUp: at + 1,
    Home: 0,
    End: count - 1,
  }[key];
  return to === undefined ? null : Math.min(count - 1, Math.max(0, to));
}
